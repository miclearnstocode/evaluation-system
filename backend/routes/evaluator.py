from __future__ import annotations

from cryptography.exceptions import InvalidTag
from flask import Blueprint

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
CENTRAL_OFFICE_TARGET_TYPES = ("director", "vice_president", "rde_director", "office")
CAMPUS_LEADERSHIP_TARGET_TYPES = ("campus_administrator", "satellite_college_director")
STUDENT_LEADER_TARGET_CODES = {
    "director": (
        "STUDENT_AFFAIRS", "SPORTS", "CULTURAL", "INTERNATIONAL_AFFAIRS",
        "ALUMNI_COMMUNITY", "IPMO", "QMR", "GRIEVANCE", "QUALITY_ASSURANCE",
        "INSTRUCTION", "DIR_SAS", "DIR_SPORTS", "DIR_CULTURAL",
    ),
    "rde_director": ("RESEARCH_OFFICE", "EXTENSION_OFFICE"),
}


def _target_access_error(user: dict[str, Any], target: dict[str, Any]) -> ApiError:
    if user.get("position_role") == "student_leader" and target.get("target_type") in STUDENT_LEADER_TARGET_CODES:
        return ApiError("This director target is unavailable to Student Leaders.", 403)
    if user.get("campus_id") == CENTRAL_OFFICE_CAMPUS_ID:
        return ApiError(
            "Central Office evaluators can evaluate active Directors, Vice Presidents, RDE Directors, and eligible Offices outside their own assignments.",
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
        "t.office_head_name, tc.name AS target_name, c.name AS campus_name "
        "FROM target_catalog tc JOIN targets t ON t.id = tc.id "
        "LEFT JOIN campuses c ON c.id = tc.campus_id "
        "LEFT JOIN offices o ON tc.target_type = 'office' AND o.id = tc.target_ref_id "
        f"WHERE tc.active = 1 AND tc.target_type IN ({placeholders}) "
        "AND (tc.target_type <> 'office' OR FIND_IN_SET(%s, o.evaluator_roles)) "
        "AND NOT EXISTS (SELECT 1 FROM user_office_assignments ua "
        "WHERE ua.user_id = %s AND ua.target_id = tc.id)"
    )
    parameters = (*CENTRAL_OFFICE_TARGET_TYPES, office_role, user["id"])
    if target_id is not None:
        query += " AND tc.id = %s"
        parameters += (target_id,)
    return fetch_all(cursor, query + " ORDER BY tc.name, tc.id", parameters)


def _load_evaluator_target(cursor: Any, target_id: int) -> dict[str, Any] | None:
    return fetch_one(
        cursor,
        "SELECT tc.id, tc.target_type, tc.code, tc.campus_id, tc.is_central, "
        "t.office_head_name, tc.name AS target_name, c.name AS campus_name, "
        "tc.active, c.active AS campus_active, o.evaluator_roles "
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
        return (
            bool(target["active"])
            and position_role in OFFICE_EVALUATOR_ROLES
            and position_role in (target["evaluator_roles"] or "").split(",")
        )
    if (
        user.get("position_role") == "teaching_faculty"
        and target.get("target_type") == "vice_president"
    ):
        return True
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
        "t.office_head_name, tc.name AS target_name, c.name AS campus_name "
        "FROM user_office_assignments ua "
        "JOIN target_catalog tc ON tc.id = ua.target_id JOIN targets t ON t.id = tc.id "
        "LEFT JOIN campuses c ON c.id = tc.campus_id "
        "WHERE ua.user_id = %s AND ua.assignment_role = 'member' AND tc.target_type <> 'office' "
        "ORDER BY tc.name",
        (user["id"],),
    )
    campus_id = user.get("campus_id")
    if campus_id is not None:
        campus_targets = fetch_all(
            cursor,
            "SELECT tc.id AS target_id, tc.target_type, tc.campus_id, tc.is_central, "
            "t.office_head_name, tc.name AS target_name, c.name AS campus_name "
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
    if user.get("position_role") == "teaching_faculty":
        vice_presidents = fetch_all(
            cursor,
            "SELECT tc.id AS target_id, tc.target_type, tc.campus_id, tc.is_central, "
            "t.office_head_name, tc.name AS target_name, c.name AS campus_name "
            "FROM target_catalog tc JOIN targets t ON t.id = tc.id "
            "LEFT JOIN campuses c ON c.id = tc.campus_id "
            "WHERE tc.target_type = 'vice_president' "
            "AND tc.active = 1 "
            "ORDER BY tc.name",
        )
        known_target_ids = {target["target_id"] for target in targets}
        targets.extend(
            target
            for target in vice_presidents
            if target["target_id"] not in known_target_ids
        )
    if user.get("position_role") in OFFICE_EVALUATOR_ROLES:
        targets.extend(fetch_all(
            cursor,
            "SELECT tc.id AS target_id, tc.target_type, tc.campus_id, tc.is_central, "
            "t.office_head_name, tc.name AS target_name, c.name AS campus_name "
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
        "t.office_head_name, tc.name AS target_name, c.name AS campus_name "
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
    cycle_id = _positive_id(request.args.get("cycle_id"), "cycle_id")
    target_id = _positive_id(request.args.get("target_id"), "target_id")
    user = request_user()
    with connection("submit") as conn:
        cursor = conn.cursor(dictionary=True)
        submission = fetch_one(
            cursor,
            "SELECT p.submission_token, c.survey_id, c.min_completion_pct, "
            "c.title AS cycle_name, s.title AS survey_title "
            "FROM participation p "
            "JOIN eval_cycles c ON c.id = p.cycle_id "
            "JOIN surveys s ON s.id = c.survey_id "
            "WHERE p.user_id = %s AND p.cycle_id = %s AND p.target_id = %s",
            (user["id"], cycle_id, target_id),
        )
        if not submission:
            raise ApiError("Evaluation not found.", 404)
        target = _load_evaluator_target(cursor, target_id)
        if not target:
            raise ApiError("Evaluation not found.", 404)
        answers = fetch_all(
            cursor,
            "SELECT ea.question_id, ea.answer_payload, q.prompt AS question, "
            "q.question_type AS question_type, q.section_id, sec.title AS section_title, "
            "sec.sort_order AS section_sort_order, q.sort_order AS question_sort_order "
            "FROM evaluator_answers ea "
            "JOIN questions q ON q.id = ea.question_id "
            "JOIN sections sec ON sec.id = q.section_id "
            "WHERE ea.submission_token = %s AND ea.cycle_id = %s AND ea.target_id = %s "
            "ORDER BY sec.sort_order, sec.id, q.sort_order, q.id",
            (response_link(submission["submission_token"]), cycle_id, target_id),
        )
        readable_answers = []
        unreadable_answers = 0
        for answer in answers:
            try:
                answer["value"] = unseal("answer", answer["answer_payload"])["value"]
            except (InvalidTag, ValueError, TypeError, AttributeError, KeyError):
                unreadable_answers += 1
                continue
            readable_answers.append(answer)
        answers = readable_answers
        survey = _load_survey(cursor, submission["survey_id"], include_scoring=True)
        scores = _receipt_scores(calculate_response_scores(
            survey["sections"], [(row["question_id"], row["value"]) for row in answers],
            submission.get("min_completion_pct", DEFAULT_MIN_COMPLETION_PCT),
        ))
        choice_question_ids = sorted(
            {
                answer["question_id"]
                for answer in answers
                if answer["question_type"] in {"single_choice", "multi_choice"}
            }
        )
        option_labels = {}
        if choice_question_ids:
            placeholders = ", ".join(["%s"] * len(choice_question_ids))
            options = fetch_all(
                cursor,
                "SELECT id, question_id, option_text FROM question_options "
                f"WHERE question_id IN ({placeholders})",
                tuple(choice_question_ids),
            )
            option_labels = {
                (option["question_id"], option["id"]): option["option_text"]
                for option in options
            }

        sections = []
        sections_by_id = {}
        for answer in answers:
            value = answer["value"]
            question_type = answer["question_type"]
            question_id = answer["question_id"]
            if question_type == "single_choice":
                value = option_labels.get((question_id, value), str(value))
            elif question_type == "multi_choice":
                value = [
                    option_labels.get((question_id, option_id), str(option_id))
                    for option_id in value
                ]
            elif question_type == "yes_no":
                value = "Yes" if value else "No"

            section = sections_by_id.get(answer["section_id"])
            if section is None:
                section = {
                    "id": answer["section_id"],
                    "title": answer["section_title"],
                    "answers": [],
                }
                sections_by_id[answer["section_id"]] = section
                sections.append(section)
            section["answers"].append(
                {
                    "question_id": question_id,
                    "question": answer["question"],
                    "answer": value,
                }
            )
        cursor.close()
    return jsonify(
        cycle_id=cycle_id,
        cycle_name=submission["cycle_name"],
        target_id=target_id,
        target_name=target["target_name"],
        campus_name=target["campus_name"],
        is_central=target["is_central"],
        survey_title=submission["survey_title"],
        scores=scores,
        sections=sections,
        warnings={"unreadable_answers": unreadable_answers},
    )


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
            "SELECT id FROM participation WHERE user_id = %s AND cycle_id = %s AND target_id = %s",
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
                "SELECT id FROM participation WHERE user_id = %s AND cycle_id = %s AND target_id = %s",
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
            submission_token = str(uuid.uuid4())
            stage = "participation"
            cursor.execute(
                "INSERT INTO participation "
                "(submission_token, user_id, cycle_id, target_id) "
                "VALUES (%s, %s, %s, %s)",
                (submission_token, user["id"], cycle_id, target_id),
            )
            response_id = str(uuid.uuid4())
            link = response_link(submission_token)
            scores = _receipt_scores(score_data)
            cursor.execute(
                "INSERT INTO evaluator_response_scores "
                "(response_id, score_link_token, cycle_id, target_id, score_payload) "
                "VALUES (%s, %s, %s, %s, %s)",
                (response_id, link, cycle_id, target_id, seal("scores", scores)),
            )
            stage = "answers"
            if individual_answers:
                encrypted_answers = []
                for question_id, answer_value in individual_answers:
                    score = score_data["question_scores"].get(question_id)
                    encrypted_answers.append((link, response_id, cycle_id, target_id, question_id, seal("answer", {
                        "value": answer_value,
                        "score": float(score) if score is not None else None,
                    })))
                cursor.executemany(
                    "INSERT INTO evaluator_answers "
                    "(submission_token, response_id, cycle_id, target_id, question_id, answer_payload) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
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
                    "(submission_token, cycle_id, target_id, question_id, comment_text) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (link, cycle_id, target_id, question_id, seal("comment", body)),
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
