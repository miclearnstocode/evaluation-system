from __future__ import annotations

from difflib import SequenceMatcher
from secrets import token_hex
from unicodedata import normalize
from flask import Blueprint, current_app

if __package__ and "." in __package__:
    from ..core import *
    from ..response_crypto import response_link, seal, unseal
    from ..scoring import DEFAULT_MIN_COMPLETION_PCT, calculate_response_scores
else:
    from core import *
    from response_crypto import response_link, seal, unseal
    from scoring import DEFAULT_MIN_COMPLETION_PCT, calculate_response_scores

bp = Blueprint("evaluator_api", __name__)

CENTRAL_OFFICE_CAMPUS_ID = 28


_NAME_TITLES = {"dr", "doctor", "mr", "mrs", "ms", "miss", "prof", "professor", "atty", "engr", "rev"}
_NAME_SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "oic", "phd", "md", "edd"}


def _name_parts(name: str | None) -> list[str]:
    normalized = normalize("NFKD", name or "").casefold()
    normalized = "".join(char for char in normalized if not 0x300 <= ord(char) <= 0x36f)
    normalized = re.sub(r"\([^)]*\)", " ", normalized)
    parts = re.findall(r"[^\W\d_]+", normalized)
    while parts and parts[0] in _NAME_TITLES:
        parts.pop(0)
    while parts and parts[-1] in _NAME_SUFFIXES:
        parts.pop()
    return parts


def _is_office_head(user: dict[str, Any], office_head_name: str | None) -> bool:
    first = _name_parts(user.get("first_name"))
    last = _name_parts(user.get("last_name"))
    head = _name_parts(office_head_name)
    if not first or not last or len(head) < 2:
        return False

    def matches(left: str, right: str) -> bool:
        return left == right or (
            min(len(left), len(right)) >= 4 and SequenceMatcher(None, left, right).ratio() >= 0.88
        )

    # Compare the first given name and the full surname, ignoring middle names.
    if len(head) > len(last) and matches(first[0], head[0]) and matches(" ".join(last), " ".join(head[-len(last):])):
        return True
    # Some directory entries use the order "Surname, Given Names".
    if "," in (office_head_name or ""):
        surname, given = office_head_name.split(",", 1)
        given_parts = _name_parts(given)
        return bool(given_parts and matches(first[0], given_parts[0]) and matches(" ".join(last), " ".join(_name_parts(surname))))
    return False


def _eligible_targets(cursor: Any, user: dict[str, Any], target_id: int | None = None) -> list[dict[str, Any]]:
    campus_id = user.get("campus_id")
    query = (
        "SELECT tc.id AS target_id, tc.target_type, tc.campus_id, tc.is_central, "
        "COALESCE(co.office_head_name, t.office_head_name) AS office_head_name, "
        "t.office_head_name AS registered_office_head_name, ert.exclude_assigned_target, "
        "COALESCE(co.office_name, tc.name) AS target_name, "
        "CASE WHEN (tc.target_type = 'office' AND LEFT(tc.code, 15) = 'CENTRAL_OFFICE_') "
        "OR (tc.target_type = 'director' AND tc.code IN ('BAC', 'DIR_BAC')) "
        "THEN 'Central Office' ELSE c.name END AS campus_name "
        "FROM evaluation_role_targets ert "
        "JOIN target_catalog tc ON tc.id = ert.target_id "
        "JOIN targets t ON t.id = tc.id "
        "LEFT JOIN campuses c ON c.id = tc.campus_id "
        "LEFT JOIN central_offices co ON tc.target_type = 'office' AND tc.code = CONCAT('CENTRAL_OFFICE_', co.id) "
        "WHERE ert.evaluator_role = %s AND tc.active = 1 "
        "AND (ert.evaluator_scope = 'any' OR (ert.evaluator_scope = 'campus' AND %s <> %s)) "
        "AND (ert.access_condition IN ('any', 'member') "
        "OR (ert.access_condition = 'same_campus' AND tc.campus_id = %s AND c.active = 1))"
    )
    role = user.get("position_role")
    params = (role, campus_id, CENTRAL_OFFICE_CAMPUS_ID, campus_id)
    if role in {"teaching_faculty", "student_leader"}:
        query += (
            " AND (tc.target_type NOT IN ('campus_administrator', 'satellite_college_director')"
            " OR (tc.campus_id = %s AND c.active = 1))"
        )
        params += (campus_id,)
    if target_id is not None:
        query += " AND tc.id = %s"
        params += (target_id,)
    targets = fetch_all(cursor, query + " ORDER BY target_name, tc.id", params)
    return [
        target for target in targets
        if not (
            target["exclude_assigned_target"]
            and _is_office_head(user, target["registered_office_head_name"])
        )
    ]


@bp.get("/api/evaluator/targets")
@require_role("evaluator")
def evaluator_targets():
    user = request_user()
    with connection("submit") as conn:
        cursor = conn.cursor(dictionary=True)
        cycles = fetch_all(
            cursor,
            "SELECT c.id AS cycle_id, c.title AS cycle_name, c.opens_at, c.closes_at, c.survey_id "
            "FROM eval_cycles c WHERE c.status = 'open' ORDER BY c.closes_at",
        )
        open_cycles = [
            cycle
            for cycle in cycles
            if _cycle_is_open({"status": "open", **cycle})
        ]
        targets = _eligible_targets(cursor, user)
        submitted = set()
        if open_cycles and targets:
            cycle_ids = [cycle["cycle_id"] for cycle in open_cycles]
            target_ids = {target["target_id"] for target in targets}
            placeholders = ", ".join(["%s"] * len(cycle_ids))
            submitted = {
                (row["cycle_id"], row["target_id"])
                for row in fetch_all(
                    cursor,
                    "SELECT cycle_id, target_id FROM participation "
                    f"WHERE user_id = %s AND cycle_id IN ({placeholders})",
                    (user["id"], *cycle_ids),
                )
                if row["target_id"] in target_ids
            }
        evaluation_targets = [
            {
                "target_id": target["target_id"],
                "target_type": target["target_type"],
                "target_name": target["target_name"],
                "office_head_name": target["office_head_name"],
                "campus_name": target["campus_name"],
                "is_central": target["is_central"],
            }
            for target in targets
        ]
        cursor.close()
    return jsonify(
        evaluator_id=user["id"],
        cycles=[{"cycle_id": cycle["cycle_id"]} for cycle in open_cycles],
        targets=evaluation_targets,
        submitted=[
            {"cycle_id": cycle_id, "target_id": target_id}
            for cycle_id, target_id in sorted(submitted)
        ],
    )


def _receipt_scores(score_data):
    return {
        "total_score": float(score_data["total_score"]) if score_data["total_score"] is not None else None,
        "mean_score": float(score_data["mean_score"]) if score_data["mean_score"] is not None else None,
        "section_count": score_data["section_count"],
        "section_scores": [
            {**section, "score": float(section["score"])}
            for section in score_data["section_scores"]
        ],
    }


@bp.get("/api/evaluator/submissions")
@require_role("evaluator")
def evaluator_submission():
    raise ApiError("Submitted answers are stored separately from evaluator accounts.", 410)


@bp.get("/api/evaluator/targets/<int:target_id>/form")
@require_role("evaluator")
def evaluator_form(target_id: int):
    cycle_id = _positive_id(request.args.get("cycle_id"), "cycle_id")
    user = request_user()
    with connection("submit") as conn:
        cursor = conn.cursor(dictionary=True)
        cycle = fetch_one(
            cursor,
            "SELECT c.id, c.survey_id, c.title AS name, c.opens_at, c.closes_at, c.status "
            "FROM eval_cycles c WHERE c.id = %s",
            (cycle_id,),
        )
        if not cycle or not _cycle_is_open(cycle):
            raise ApiError("This evaluation cycle is not open.", 409)
        targets = _eligible_targets(cursor, user, target_id)
        if not targets:
            raise ApiError("This evaluation target is unavailable to you.", 403)
        target = targets[0]
        previous = fetch_one(
            cursor,
            "SELECT 1 FROM participation WHERE user_id = %s AND cycle_id = %s AND target_id = %s",
            (user["id"], cycle_id, target_id),
        )
        if previous:
            raise ApiError("You have already submitted this evaluation.", 409)
        survey = _load_survey(cursor, cycle["survey_id"])
        if survey["status"] != "published":
            raise ApiError("This survey is not available.", 409)
        cursor.close()
    return jsonify(
        cycle_id=cycle_id,
        cycle_name=cycle.get("name"),
        evaluator_id=user["id"],
        target_id=target_id,
        target_name=target["target_name"],
        position_role=user.get("position_role"),
        survey_title=survey["title"],
        description=survey["description"],
        sections=survey["sections"],
    )


def _submission_receipt_key(request_id, user_id, cycle_id, target_id):
    if not isinstance(request_id, str):
        raise ApiError("Invalid submission request ID.")
    try:
        identifier = uuid.UUID(request_id)
        if identifier.version != 4:
            raise ValueError
    except ValueError:
        raise ApiError("Invalid submission request ID.") from None
    return response_link(f"receipt:{user_id}:{cycle_id}:{target_id}:{identifier.hex}")


def _receipt_storage_unavailable(error):
    if error.errno not in {1142, 1143, 1146}:
        return False
    current_app.logger.warning("Submission receipt storage unavailable (MySQL error %s).", error.errno)
    return True


def _read_submission_receipt(cursor, key):
    try:
        record = fetch_one(cursor, "SELECT receipt_payload FROM evaluation_submission_receipts WHERE receipt_key = %s", (key,))
    except mysql.connector.Error as error:
        if not _receipt_storage_unavailable(error):
            raise
        return None
    return unseal("submission_receipt", record["receipt_payload"]) if record else None


def _write_submission_receipt(cursor, key, receipt):
    try:
        cursor.execute(
            "INSERT INTO evaluation_submission_receipts (receipt_key, receipt_payload) VALUES (%s, %s)",
            (key, seal("submission_receipt", receipt)),
        )
    except mysql.connector.Error as error:
        if not _receipt_storage_unavailable(error):
            raise


def _has_recorded_submission(cursor, user_id, cycle_id, target_id):
    return fetch_one(
        cursor,
        "SELECT 1 FROM participation WHERE user_id = %s AND cycle_id = %s AND target_id = %s",
        (user_id, cycle_id, target_id),
    ) is not None


@bp.post("/api/evaluator/submission-receipt")
@require_role("evaluator")
def submission_receipt():
    payload = _json_body()
    user = request_user()
    cycle_id = _positive_id(payload.get("cycle_id"), "cycle_id")
    target_id = _positive_id(payload.get("target_id"), "target_id")
    key = _submission_receipt_key(payload.get("request_id"), user["id"], cycle_id, target_id)
    with connection("submit") as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            receipt = _read_submission_receipt(cursor, key)
            if receipt is None and _has_recorded_submission(cursor, user["id"], cycle_id, target_id):
                receipt = {"status": "submitted"}
        finally:
            cursor.close()
    if receipt is None:
        raise ApiError("Submission receipt not found.", 404)
    return jsonify(receipt)


@bp.post("/api/evaluator/submit")
@require_role("evaluator")
def submit_evaluation():
    user = request_user()
    payload = _json_body()
    cycle_id = _positive_id(payload.get("cycle_id"), "cycle_id")
    target_id = _positive_id(payload.get("target_id"), "target_id")
    request_id = payload.get("request_id")
    key = None if request_id is None else _submission_receipt_key(request_id, user["id"], cycle_id, target_id)
    with connection("submit") as conn:
        cursor = conn.cursor(dictionary=True)
        stage = ""
        try:
            conn.start_transaction()
            if key is not None:
                receipt = _read_submission_receipt(cursor, key)
                if receipt is not None:
                    return jsonify(receipt)
            cycle = fetch_one(
                cursor,
                "SELECT id, survey_id, min_completion_pct, opens_at, closes_at, status FROM eval_cycles "
                "WHERE id = %s LOCK IN SHARE MODE",
                (cycle_id,),
            )
            if not cycle or not _cycle_is_open(cycle):
                raise ApiError("This evaluation cycle is not open.", 409)
            if not _eligible_targets(cursor, user, target_id):
                raise ApiError("This evaluation target is unavailable to you.", 403)
            if _has_recorded_submission(cursor, user["id"], cycle_id, target_id):
                if key is not None:
                    receipt = _read_submission_receipt(cursor, key)
                    if receipt is not None:
                        return jsonify(receipt)
                raise ApiError("You have already submitted this evaluation.", 409)
            survey = _load_survey(
                cursor,
                cycle["survey_id"],
                include_scoring=True,
            )
            if survey["status"] != "published":
                raise ApiError("This survey is not available.", 409)
            cursor.execute(
                "INSERT IGNORE INTO cycle_targets (cycle_id, target_id) VALUES (%s, %s)",
                (cycle_id, target_id),
            )
            questions = [
                question
                for section in survey["sections"]
                for question in section["questions"]
            ]
            _, comments, individual_answers = validate_questions(questions, payload.get("answers"))
            score_data = calculate_response_scores(
                survey["sections"], individual_answers, cycle.get("min_completion_pct", DEFAULT_MIN_COMPLETION_PCT),
            )
            stage = "participation"
            cursor.execute(
                "INSERT INTO participation "
                "(user_id, cycle_id, target_id) "
                "VALUES (%s, %s, %s)",
                (user["id"], cycle_id, target_id),
            )
            response_id = str(uuid.uuid4())
            link = token_hex(32)
            scores = _receipt_scores(score_data)
            cursor.execute(
                "INSERT INTO evaluator_response_scores "
                "(response_id, score_link_token, cycle_id, target_id, score_payload, id) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (response_id, link, cycle_id, target_id, seal("scores", scores), str(uuid.uuid4())),
            )
            stage = "answers"
            if individual_answers:
                encrypted_answers = []
                for question_id, answer_value in individual_answers:
                    score = score_data["question_scores"].get(question_id)
                    encrypted_answers.append((response_id, question_id, seal("answer", {
                        "value": answer_value,
                        "score": float(score) if score is not None else None,
                    }), str(uuid.uuid4())))
                cursor.executemany(
                    "INSERT INTO evaluator_answers "
                    "(response_id, question_id, answer_payload, id) "
                    "VALUES (%s, %s, %s, %s)",
                    encrypted_answers,
                )
            for question_id, body in comments:
                cursor.execute(
                    "INSERT INTO comments "
                    "(submission_token, question_id, comment_text, id) "
                    "VALUES (%s, %s, %s, %s)",
                    (link, question_id, seal("comment", body), str(uuid.uuid4())),
                )
            receipt = {
                "status": "submitted",
                **scores,
                "question_scores": {
                    str(question_id): float(score) if score is not None else None
                    for question_id, score in score_data["question_scores"].items()
                },
            }
            if key is not None:
                _write_submission_receipt(cursor, key, receipt)
            conn.commit()
        except mysql.connector.IntegrityError as error:
            conn.rollback()
            if error.errno == 1062 and stage == "participation":
                if key is not None:
                    receipt = _read_submission_receipt(cursor, key)
                    if receipt is not None:
                        return jsonify(receipt)
                raise ApiError("You have already submitted this evaluation.", 409) from None
            raise
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
    return jsonify(receipt), 201
