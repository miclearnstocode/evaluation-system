from __future__ import annotations

from secrets import token_hex
from flask import Blueprint

if __package__ and "." in __package__:
    from ..core import *
    from ..response_crypto import seal
    from ..scoring import DEFAULT_MIN_COMPLETION_PCT, calculate_response_scores
else:
    from core import *
    from response_crypto import seal
    from scoring import DEFAULT_MIN_COMPLETION_PCT, calculate_response_scores

bp = Blueprint("evaluator_api", __name__)

CENTRAL_OFFICE_CAMPUS_ID = 28
LEADERSHIP_TARGET_TYPES = ("director", "vice_president", "rde_director")
CENTRAL_OFFICE_TARGET_TYPES = (*LEADERSHIP_TARGET_TYPES, "office")
CAMPUS_LEADERSHIP_TARGET_TYPES = ("campus_administrator", "satellite_college_director")
SELF_EVALUATION_RESTRICTED_ROLES = {
    "campus_administrator_satellite_director", "director", "vice_president",
}
STUDENT_LEADER_TARGET_CODES = {
    "director": (
        "STUDENT_AFFAIRS", "SPORTS", "CULTURAL", "INTERNATIONAL_AFFAIRS",
        "ALUMNI_COMMUNITY", "IPMO", "QMR", "GRIEVANCE", "QUALITY_ASSURANCE",
        "INSTRUCTION", "DIR_SAS", "DIR_SPORTS", "DIR_CULTURAL",
    ),
    "rde_director": ("RESEARCH_OFFICE", "EXTENSION_OFFICE"),
}


def _exclude_assigned_offices(cursor: Any, user: dict[str, Any]) -> set[int]:
    if user.get("position_role") not in SELF_EVALUATION_RESTRICTED_ROLES:
        return set()
    return {
        row["target_id"] for row in fetch_all(
            cursor, "SELECT target_id FROM user_office_assignments WHERE user_id = %s", (user["id"],),
        )
    }


def _target_access_error(user: dict[str, Any], target: dict[str, Any]) -> ApiError:
    if user.get("position_role") == "student_leader" and target.get("target_type") in STUDENT_LEADER_TARGET_CODES:
        return ApiError("This director target is unavailable to Student Leaders.", 403)
    if user.get("campus_id") == CENTRAL_OFFICE_CAMPUS_ID:
        return ApiError(
            "Central Office evaluators can evaluate active Directors, Vice Presidents, RDE Directors, and eligible Offices.",
            403,
        )
    if target.get("target_type") in CAMPUS_LEADERSHIP_TARGET_TYPES:
        return ApiError("You can evaluate only campus leadership targets assigned to your campus.", 403)
    if target.get("target_type") == "office":
        return ApiError("Your evaluator role cannot evaluate this office.", 403)
    return ApiError("You can evaluate only offices/units selected in your membership.", 403)


def _central_office_targets(cursor: Any, user: dict[str, Any], target_id: int | None = None) -> list[dict[str, Any]]:
    position_role = user.get("position_role")
    office_role = position_role if position_role in OFFICE_EVALUATOR_ROLES else None
    placeholders = ", ".join(["%s"] * len(CENTRAL_OFFICE_TARGET_TYPES))
    query = (
        "SELECT tc.id AS target_id, tc.target_type, tc.campus_id, tc.is_central, "
        "t.office_head_name, tc.name AS target_name, CASE WHEN (tc.target_type = 'office' AND LEFT(tc.code, 15) = 'CENTRAL_OFFICE_') OR (tc.target_type = 'director' AND tc.code IN ('BAC', 'DIR_BAC')) THEN 'Central Office' ELSE c.name END AS campus_name "
        "FROM target_catalog tc JOIN targets t ON t.id = tc.id "
        "LEFT JOIN campuses c ON c.id = tc.campus_id "
        "LEFT JOIN offices o ON tc.target_type = 'office' AND o.id = tc.target_ref_id "
        f"WHERE tc.active = 1 AND tc.target_type IN ({placeholders}) "
        "AND (tc.target_type <> 'office' OR FIND_IN_SET(%s, o.evaluator_roles)) "
    )
    parameters = (*CENTRAL_OFFICE_TARGET_TYPES, office_role)
    if target_id is not None:
        query += " AND tc.id = %s"
        parameters += (target_id,)
    return fetch_all(cursor, query + " ORDER BY tc.name, tc.id", parameters)


def _load_evaluator_target(cursor: Any, target_id: int) -> dict[str, Any] | None:
    return fetch_one(
        cursor,
        "SELECT tc.id, tc.target_type, tc.code, tc.campus_id, tc.is_central, "
        "t.office_head_name, tc.name AS target_name, CASE WHEN (tc.target_type = 'office' AND LEFT(tc.code, 15) = 'CENTRAL_OFFICE_') OR (tc.target_type = 'director' AND tc.code IN ('BAC', 'DIR_BAC')) THEN 'Central Office' ELSE c.name END AS campus_name, "
        "tc.active, c.active AS campus_active, CAST(o.evaluator_roles AS CHAR) AS evaluator_roles "
        "FROM target_catalog tc JOIN targets t ON t.id = tc.id LEFT JOIN campuses c ON c.id = tc.campus_id "
        "LEFT JOIN offices o ON tc.target_type = 'office' AND o.id = tc.target_ref_id "
        "WHERE tc.id = %s",
        (target_id,),
    )


def _has_evaluator_target_access(
    cursor: Any,
    user: dict[str, Any],
    target: dict[str, Any],
) -> bool:
    if (target.get("id") or target.get("target_id")) in _exclude_assigned_offices(cursor, user):
        raise ApiError("You cannot evaluate an office you are assigned to.", 403)
    if user.get("position_role") == "student_leader" and target.get("target_type") in STUDENT_LEADER_TARGET_CODES:
        return bool(target.get("active")) and target.get("code") in STUDENT_LEADER_TARGET_CODES[target["target_type"]]
    if user.get("campus_id") == CENTRAL_OFFICE_CAMPUS_ID:
        target_id = target.get("id") or target.get("target_id")
        if not target_id or target.get("target_type") not in CENTRAL_OFFICE_TARGET_TYPES:
            return False
        return bool(_central_office_targets(cursor, user, target_id))
    if target.get("target_type") in CAMPUS_LEADERSHIP_TARGET_TYPES:
        return bool(
            target.get("active")
            and target.get("campus_active")
            and user.get("campus_id") is not None
            and target.get("campus_id") == user.get("campus_id")
        )
    if target.get("target_type") == "office":
        position_role = user.get("position_role")
        roles = target["evaluator_roles"]
        if isinstance(roles, str):
            roles = roles.split(",")
        return (
            bool(target["active"])
            and position_role in OFFICE_EVALUATOR_ROLES
            and position_role in (roles or ())
        )
    if target.get("target_type") in LEADERSHIP_TARGET_TYPES:
        return bool(target.get("active"))
    target_id = target.get("id") or target.get("target_id")
    if not target_id:
        return False
    return fetch_one(
        cursor,
        "SELECT 1 FROM user_office_assignments "
        "WHERE user_id = %s AND target_id = %s AND assignment_role = 'member'",
        (user["id"], target_id),
    ) is not None


def _assigned_evaluation_targets(cursor: Any, user: dict[str, Any]) -> list[dict[str, Any]]:
    targets = fetch_all(
        cursor,
        "SELECT tc.id AS target_id, tc.target_type, tc.campus_id, tc.is_central, "
        "t.office_head_name, tc.name AS target_name, CASE WHEN (tc.target_type = 'office' AND LEFT(tc.code, 15) = 'CENTRAL_OFFICE_') OR (tc.target_type = 'director' AND tc.code IN ('BAC', 'DIR_BAC')) THEN 'Central Office' ELSE c.name END AS campus_name "
        "FROM target_catalog tc JOIN targets t ON t.id = tc.id "
        "LEFT JOIN campuses c ON c.id = tc.campus_id "
        "WHERE tc.active = 1 AND tc.target_type <> 'office' AND ("
        "tc.target_type IN (%s, %s, %s) OR EXISTS ("
        "SELECT 1 FROM user_office_assignments ua WHERE ua.target_id = tc.id "
        "AND ua.user_id = %s AND ua.assignment_role = 'member')) "
        "ORDER BY tc.name",
        (*LEADERSHIP_TARGET_TYPES, user["id"]),
    )
    campus_id = user.get("campus_id")
    if campus_id is not None:
        campus_targets = fetch_all(
            cursor,
            "SELECT tc.id AS target_id, tc.target_type, tc.campus_id, tc.is_central, "
            "t.office_head_name, tc.name AS target_name, CASE WHEN (tc.target_type = 'office' AND LEFT(tc.code, 15) = 'CENTRAL_OFFICE_') OR (tc.target_type = 'director' AND tc.code IN ('BAC', 'DIR_BAC')) THEN 'Central Office' ELSE c.name END AS campus_name "
            "FROM target_catalog tc JOIN targets t ON t.id = tc.id JOIN campuses c ON c.id = tc.campus_id "
            "WHERE tc.target_type IN (%s, %s) AND tc.campus_id = %s "
            "AND tc.active = 1 AND c.active = 1 ORDER BY tc.name",
            (*CAMPUS_LEADERSHIP_TARGET_TYPES, campus_id),
        )
        known_target_ids = {target["target_id"] for target in targets}
        targets.extend(
            target
            for target in campus_targets
            if target["target_id"] not in known_target_ids
        )
    if user.get("position_role") in OFFICE_EVALUATOR_ROLES:
        targets.extend(fetch_all(
            cursor,
            "SELECT tc.id AS target_id, tc.target_type, tc.campus_id, tc.is_central, "
            "t.office_head_name, tc.name AS target_name, CASE WHEN (tc.target_type = 'office' AND LEFT(tc.code, 15) = 'CENTRAL_OFFICE_') OR (tc.target_type = 'director' AND tc.code IN ('BAC', 'DIR_BAC')) THEN 'Central Office' ELSE c.name END AS campus_name "
            "FROM target_catalog tc JOIN targets t ON t.id = tc.id "
            "JOIN offices o ON tc.target_ref_id = o.id "
            "LEFT JOIN campuses c ON c.id = tc.campus_id "
            "WHERE tc.target_type = 'office' AND tc.active = 1 "
            "AND FIND_IN_SET(%s, o.evaluator_roles) ORDER BY tc.name",
            (user["position_role"],),
        ))
    return targets


def _student_leader_director_targets(cursor: Any) -> list[dict[str, Any]]:
    filters = []
    parameters = []
    for target_type, codes in STUDENT_LEADER_TARGET_CODES.items():
        placeholders = ", ".join(["%s"] * len(codes))
        filters.append(f"(tc.target_type = %s AND tc.code IN ({placeholders}))")
        parameters.extend((target_type, *codes))
    return fetch_all(
        cursor,
        "SELECT tc.id AS target_id, tc.target_type, tc.campus_id, tc.is_central, "
        "t.office_head_name, tc.name AS target_name, CASE WHEN (tc.target_type = 'office' AND LEFT(tc.code, 15) = 'CENTRAL_OFFICE_') OR (tc.target_type = 'director' AND tc.code IN ('BAC', 'DIR_BAC')) THEN 'Central Office' ELSE c.name END AS campus_name "
        "FROM target_catalog tc JOIN targets t ON t.id = tc.id LEFT JOIN campuses c ON c.id = tc.campus_id "
        f"WHERE tc.active = 1 AND ({' OR '.join(filters)}) ORDER BY tc.name, tc.id",
        tuple(parameters),
    )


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
        targets = (
            _central_office_targets(cursor, user)
            if user.get("campus_id") == CENTRAL_OFFICE_CAMPUS_ID
            else _assigned_evaluation_targets(cursor, user)
        )
        if user.get("position_role") == "student_leader":
            targets = [
                target for target in targets if target["target_type"] not in STUDENT_LEADER_TARGET_CODES
            ] + _student_leader_director_targets(cursor)
        excluded_targets = _exclude_assigned_offices(cursor, user)
        targets = [target for target in targets if target["target_id"] not in excluded_targets]
        open_cycles = [
            cycle
            for cycle in cycles
            if _cycle_is_open({"status": "open", **cycle})
        ]
        items = []
        for cycle in open_cycles:
            for target in targets:
                previous = fetch_one(
                    cursor,
                    "SELECT 1 FROM participation p "
                    "WHERE p.user_id = %s AND p.cycle_id = %s AND p.target_id = %s",
                    (user["id"], cycle["cycle_id"], target["target_id"]),
                )
                items.append(
                    {
                        "cycle_id": cycle["cycle_id"],
                        "target_id": target["target_id"],
                        "target_type": target["target_type"],
                        "target_name": target["target_name"],
                        "office_head_name": target["office_head_name"],
                        "campus_name": target["campus_name"],
                        "is_central": target["is_central"],
                        "submitted": previous is not None,
                    }
                )
        if not open_cycles:
            items = [
                {
                    "cycle_id": None,
                    "target_id": target["target_id"],
                    "target_type": target["target_type"],
                    "target_name": target["target_name"],
                    "office_head_name": target["office_head_name"],
                    "campus_name": target["campus_name"],
                    "is_central": target["is_central"],
                    "submitted": False,
                }
                for target in targets
            ]
        cursor.close()
    return jsonify(items=items)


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
        target = _load_evaluator_target(cursor, target_id)
        if not target:
            raise ApiError("Target not found.", 404)
        if not _has_evaluator_target_access(cursor, user, target):
            raise _target_access_error(user, target)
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
        target_id=target_id,
        target_name=target["target_name"],
        position_role=user.get("position_role"),
        survey_title=survey["title"],
        description=survey["description"],
        sections=survey["sections"],
    )


@bp.post("/api/evaluator/submit")
@require_role("evaluator")
def submit_evaluation():
    user = request_user()
    payload = _json_body()
    cycle_id = _positive_id(payload.get("cycle_id"), "cycle_id")
    target_id = _positive_id(payload.get("target_id"), "target_id")
    with connection("submit") as conn:
        cursor = conn.cursor(dictionary=True)
        stage = ""
        try:
            conn.start_transaction()
            cycle = fetch_one(
                cursor,
                "SELECT id, survey_id, min_completion_pct, opens_at, closes_at, status FROM eval_cycles "
                "WHERE id = %s LOCK IN SHARE MODE",
                (cycle_id,),
            )
            if not cycle or not _cycle_is_open(cycle):
                raise ApiError("This evaluation cycle is not open.", 409)
            target = _load_evaluator_target(cursor, target_id)
            if not target:
                raise ApiError("Target not found.", 404)
            if not _has_evaluator_target_access(cursor, user, target):
                raise _target_access_error(user, target)
            existing = fetch_one(
                cursor,
                "SELECT 1 FROM participation WHERE user_id = %s AND cycle_id = %s AND target_id = %s",
                (user["id"], cycle_id, target_id),
            )
            if existing:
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
                    encrypted_answers.append((link, response_id, question_id, seal("answer", {
                        "value": answer_value,
                        "score": float(score) if score is not None else None,
                    }), str(uuid.uuid4())))
                cursor.executemany(
                    "INSERT INTO evaluator_answers "
                    "(submission_token, response_id, question_id, answer_payload, id) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    encrypted_answers,
                )
            cursor.execute(
                "INSERT INTO response_counts (cycle_id, target_id, total_submissions) "
                "VALUES (%s, %s, 1) ON DUPLICATE KEY UPDATE total_submissions = total_submissions + 1",
                (cycle_id, target_id),
            )
            for question_id, body in comments:
                cursor.execute(
                    "INSERT INTO comments "
                    "(submission_token, cycle_id, target_id, question_id, comment_text, id) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    (link, cycle_id, target_id, question_id, seal("comment", body), str(uuid.uuid4())),
                )
            conn.commit()
        except mysql.connector.IntegrityError as error:
            conn.rollback()
            if error.errno == 1062 and stage == "participation":
                raise ApiError("You have already submitted this evaluation.", 409) from None
            raise
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
    return jsonify(
        status="submitted",
        **scores,
        question_scores={
            str(question_id): float(score) if score is not None else None
            for question_id, score in score_data["question_scores"].items()
        },
    ), 201
