from __future__ import annotations
import re
from flask import Blueprint

if __package__ and "." in __package__:
    from ..core import *
    from ..response_crypto import response_link
    from ..target_results import completion_percentage, compute_target_results, load_result_cycle
else:
    from core import *
    from response_crypto import response_link
    from target_results import completion_percentage, compute_target_results, load_result_cycle

bp = Blueprint("admin_api", __name__)

TARGET_ENTITIES = {
    "vice_president": ("vice_presidents", "vice_president_id", False),
    "campus_administrator": ("campus_administrators", "campus_administrator_id", True),
    "satellite_college_director": ("satellite_college_directors", "satellite_college_director_id", True),
    "director": ("directors", "director_id", False),
    "rde_director": ("rde_directors", "rde_director_id", False),
    "rde_center_director": ("rde_center_directors", "rde_center_director_id", False),
    "office": ("offices", "office_id", False),
}


def _redact_email_addresses(text: str) -> str:
    return re.sub(
        r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
        "[email redacted]",
        text,
        flags=re.IGNORECASE,
    )


def _result_cycles(cursor: Any) -> list[dict[str, Any]]:
    cycles = fetch_all(
        cursor,
        "SELECT id, title AS name, status, opens_at, closes_at "
        "FROM eval_cycles WHERE status IN ('open', 'closed') "
        "ORDER BY opens_at DESC, id DESC",
    )
    return [
        cycle
        for cycle in cycles
        if cycle["status"] == "closed" or _cycle_is_open(cycle)
    ]


def _generated_code(name: str) -> str:
    base = re.sub(r"[^A-Z0-9]+", "_", name.upper()).strip("_")[:35] or "TARGET"
    return f"{base}_{uuid.uuid4().hex[:8].upper()}"


def _create_target(
    cursor: Any,
    target_type: str,
    code: str,
    name: str,
    campus_id: int | None,
    is_central: bool,
) -> int:
    entity = TARGET_ENTITIES.get(target_type)
    if entity is None:
        raise ApiError("Choose a valid target type.")
    table, reference_column, requires_campus = entity
    if requires_campus and campus_id is None:
        raise ApiError("This target type must be assigned to a campus.")
    if requires_campus:
        cursor.execute(
            f"INSERT INTO {table} (code, title, campus_id) VALUES (%s, %s, %s)",
            (code, name, campus_id),
        )
    else:
        cursor.execute(f"INSERT INTO {table} (code, title) VALUES (%s, %s)", (code, name))
    entity_id = cursor.lastrowid
    cursor.execute(
        f"INSERT INTO targets (target_type, {reference_column}, campus_id, is_central) "
        "VALUES (%s, %s, %s, %s)",
        (target_type, entity_id, campus_id, is_central),
    )
    return cursor.lastrowid


def _update_target(cursor: Any, target_id: int, name: str | None = None, active: bool | None = None) -> None:
    target = fetch_one(
        cursor,
        "SELECT id, target_type, target_ref_id FROM target_catalog WHERE id = %s",
        (target_id,),
    )
    if not target:
        raise ApiError("Target not found.", 404)
    table = TARGET_ENTITIES[target["target_type"]][0]
    if name is not None:
        cursor.execute(f"UPDATE {table} SET title = %s WHERE id = %s", (name, target["target_ref_id"]))
    if active is not None:
        cursor.execute("UPDATE targets SET active = %s WHERE id = %s", (active, target_id))


def _result_section_means(report):
    return [
        {"section_id": section["section_id"], "title": section["title"], "mean_score": section["score"]}
        for section in report["section_scores"]
    ]


def _result_comments(report, *, status=None, include_hidden=False):
    return [
        {**row, "body": _redact_email_addresses(row["body"])}
        for row in report["comments"]
        if (status is None or row["status"] == status)
        and (include_hidden or row["status"] != "hidden")
    ]


def _result_metadata(report):
    return {key: report[key] for key in (
        "status", "valid_count", "excluded_count", "min_completion_pct_used", "warnings",
    )}


def _retract_submission(cursor: Any, submission_token: str) -> None:
    participation = fetch_one(
        cursor,
        "SELECT cycle_id, target_id FROM participation WHERE submission_token = %s",
        (submission_token,),
    )
    if not participation:
        return
    link = response_link(submission_token)
    cursor.execute("DELETE FROM evaluator_answers WHERE submission_token = %s", (link,))
    cursor.execute("DELETE FROM comments WHERE submission_token = %s", (link,))
    cursor.execute("DELETE FROM evaluator_response_scores WHERE score_link_token = %s", (link,))
    cursor.execute(
        "UPDATE response_counts SET total_submissions = total_submissions - 1 "
        "WHERE cycle_id = %s AND target_id = %s AND total_submissions > 0",
        (participation["cycle_id"], participation["target_id"]),
    )
    cursor.execute(
        "DELETE FROM response_counts WHERE cycle_id = %s AND target_id = %s AND total_submissions = 0",
        (participation["cycle_id"], participation["target_id"]),
    )
    cursor.execute("DELETE FROM participation WHERE submission_token = %s", (submission_token,))


@bp.get("/api/admin/campuses")
@require_role("admin")
def list_campuses():
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        rows = fetch_all(cursor, "SELECT id, code, name, is_central, active FROM campuses ORDER BY name")
        cursor.close()
    return jsonify(items=rows)


@bp.post("/api/admin/campuses")
@require_role("admin")
def create_campus():
    payload = _json_body()
    code = str(payload.get("code", "")).strip().upper()
    name = str(payload.get("name", "")).strip()
    if not code or len(code) > 20 or not name or len(name) > 150:
        raise ApiError("A campus code and name are required.")
    is_central = _bool_value(payload.get("is_central", False), "is_central")
    with connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO campuses (code, name, location_code, is_central) VALUES (%s, %s, %s, %s)",
            (code, name, code, is_central),
        )
        campus_id = cursor.lastrowid
        conn.commit()
        cursor.close()
    return jsonify(id=campus_id), 201


@bp.patch("/api/admin/campuses/<int:campus_id>")
@require_role("admin")
def update_campus(campus_id: int):
    payload = _json_body()
    allowed = {"code", "name", "is_central", "active"}
    updates = {key: payload[key] for key in allowed if key in payload}
    if not updates:
        raise ApiError("Provide at least one campus field to update.")
    for key in ("code", "name"):
        if key in updates:
            updates[key] = str(updates[key]).strip()
            if not updates[key]:
                raise ApiError(f"{key} cannot be empty.")
    for key in ("is_central", "active"):
        if key in updates:
            updates[key] = _bool_value(updates[key], key)
    if "code" in updates:
        updates["location_code"] = updates["code"].upper()
        updates["code"] = updates["code"].upper()
    query = ", ".join(f"{key} = %s" for key in updates)
    with connection() as conn:
        cursor = conn.cursor()
        cursor.execute(f"UPDATE campuses SET {query} WHERE id = %s", (*updates.values(), campus_id))
        if cursor.rowcount == 0:
            raise ApiError("Campus not found.", 404)
        conn.commit()
        cursor.close()
    return jsonify(status="ok")


@bp.get("/api/admin/offices")
@require_role("admin")
def list_offices():
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        rows = fetch_all(
            cursor,
            "SELECT tc.id, tc.campus_id, tc.name, tc.is_central, "
            "tc.target_type AS office_type, tc.active, o.evaluator_roles, "
            "c.name AS campus_name FROM target_catalog tc "
            "LEFT JOIN campuses c ON c.id = tc.campus_id "
            "LEFT JOIN offices o ON tc.target_type = 'office' AND o.id = tc.target_ref_id "
            "ORDER BY c.name, tc.name",
        )
        cursor.close()
    for row in rows:
        roles = row.pop("evaluator_roles")
        if row["office_type"] == "office":
            row["evaluator_roles"] = roles.split(",") if roles else []
    return jsonify(items=rows)


@bp.post("/api/admin/offices")
@require_role("admin")
def create_office():
    payload = _json_body()
    campus_id = _positive_id(payload.get("campus_id"), "campus_id") if payload.get("campus_id") else None
    name = str(payload.get("name", "")).strip()
    target_type = payload.get("target_type")
    if target_type is None:
        target_type = "director" if payload.get("office_type") == "central_admin" else "satellite_college_director"
    if not name or len(name) > 255 or not isinstance(target_type, str) or target_type not in TARGET_ENTITIES:
        raise ApiError("A valid target name and type are required.")
    evaluator_roles = payload.get("evaluator_roles")
    if target_type == "office" and (
        not isinstance(evaluator_roles, list)
        or not evaluator_roles
        or any(not isinstance(role, str) or role not in OFFICE_EVALUATOR_ROLES for role in evaluator_roles)
    ):
        raise ApiError("Select at least one eligible evaluator role for this office.")
    is_central = (
        _bool_value(payload["is_central"], "is_central")
        if "is_central" in payload
        else target_type in {"vice_president", "director"}
    )
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        if campus_id is not None:
            campus = fetch_one(cursor, "SELECT id, active, is_central FROM campuses WHERE id = %s", (campus_id,))
            if not campus or not campus["active"]:
                raise ApiError("Campus not found or inactive.", 404)
            if "is_central" not in payload:
                is_central = bool(campus["is_central"])
        code = str(payload.get("code") or _generated_code(name)).strip().upper()
        if not code or len(code) > 50:
            raise ApiError("A valid target code is required.")
        target_id = _create_target(cursor, target_type, code, name, campus_id, is_central)
        if target_type == "office":
            cursor.execute(
                "UPDATE offices o JOIN targets t ON t.office_id = o.id "
                "SET o.evaluator_roles = %s WHERE t.id = %s",
                (",".join(sorted(set(evaluator_roles))), target_id),
            )
            cursor.execute(
                "INSERT IGNORE INTO cycle_targets (cycle_id, target_id) "
                "SELECT id, %s FROM eval_cycles WHERE status = 'draft' "
                "OR (status = 'open' AND closes_at > UTC_TIMESTAMP())",
                (target_id,),
            )
        conn.commit()
        cursor.close()
    return jsonify(id=target_id), 201


@bp.patch("/api/admin/offices/<int:office_id>")
@require_role("admin")
def update_office(office_id: int):
    payload = _json_body()
    allowed = {"name", "active"}
    updates = {key: payload[key] for key in allowed if key in payload}
    if not updates:
        raise ApiError("Provide a name or active status.")
    if "active" in updates:
        updates["active"] = _bool_value(updates["active"], "active")
    if "name" in updates:
        updates["name"] = str(updates["name"]).strip()
        if not updates["name"] or len(updates["name"]) > 255:
            raise ApiError("Target name must contain 1 to 255 characters.")
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        _update_target(cursor, office_id, updates.get("name"), updates.get("active"))
        conn.commit()
        cursor.close()
    return jsonify(status="ok")


@bp.get("/api/admin/administrators")
@require_role("admin")
def list_administrators():
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        rows = fetch_all(
            cursor,
            "SELECT tc.id, tc.id AS office_id, tc.name, tc.active, "
            "tc.name AS office_name, tc.campus_id, c.name AS campus_name, "
            "tc.target_type FROM target_catalog tc "
            "LEFT JOIN campuses c ON c.id = tc.campus_id "
            "WHERE tc.target_type IN ('campus_administrator', 'satellite_college_director') "
            "ORDER BY tc.name",
        )
        for row in rows:
            row["position"] = None
            row["full_name"] = row["name"]
        cursor.close()
    return jsonify(items=rows)


@bp.post("/api/admin/administrators")
@require_role("admin")
def create_administrator():
    payload = _json_body()
    office_id = _positive_id(payload.get("office_id"), "office_id")
    name = str(payload.get("name", "")).strip()
    position = str(payload.get("position", "")).strip() or None
    if not name or len(name) > 255:
        raise ApiError("A valid administrator name is required.")
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        office = fetch_one(
            cursor,
            "SELECT id, campus_id, target_type, is_central FROM target_catalog WHERE id = %s",
            (office_id,),
        )
        if not office:
            raise ApiError("Target not found.", 404)
        if office["campus_id"] is None:
            raise ApiError("Choose a campus-specific target before creating an administrator target.")
        title = f"{name} — {position}" if position else name
        code = _generated_code(title)
        administrator_id = _create_target(
            cursor,
            "campus_administrator",
            code,
            title,
            office["campus_id"],
            bool(office["is_central"]),
        )
        conn.commit()
        cursor.close()
    return jsonify(id=administrator_id), 201


@bp.patch("/api/admin/administrators/<int:administrator_id>")
@require_role("admin")
def update_administrator(administrator_id: int):
    payload = _json_body()
    allowed = {"name", "active"}
    if set(payload) - allowed:
        raise ApiError("Only administrator name and active status can be changed.")
    updates = {key: payload[key] for key in allowed if key in payload}
    if not updates:
        raise ApiError("Provide at least one administrator field to update.")
    if "active" in updates:
        updates["active"] = _bool_value(updates["active"], "active")
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        name = updates.get("name")
        if name is not None:
            name = str(name).strip()
            if not name or len(name) > 255:
                raise ApiError("Administrator name must contain 1 to 255 characters.")
        _update_target(cursor, administrator_id, name, updates.get("active"))
        conn.commit()
        cursor.close()
    return jsonify(status="ok")


@bp.get("/api/admin/targets")
@require_role()
def list_targets():
    if request_user()["role"] not in {"admin", "super_admin"}:
        raise ApiError("You do not have permission to access this resource.", 403)
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        if request_user()["role"] == "super_admin":
            target_ids = {
                target["target_id"]
                for cycle in _result_cycles(cursor)
                for target in fetch_all(
                    cursor,
                    "SELECT target_id FROM cycle_targets WHERE cycle_id = %s",
                    (cycle["id"],),
                )
            }
            rows = []
            if target_ids:
                placeholders = ", ".join(["%s"] * len(target_ids))
                rows = fetch_all(
                    cursor,
                    "SELECT tc.id, tc.target_type, tc.campus_id, tc.is_central, "
                    "c.name AS campus_name, tc.name FROM target_catalog tc "
                    "LEFT JOIN campuses c ON c.id = tc.campus_id "
                    f"WHERE tc.id IN ({placeholders}) AND tc.active = 1 "
                    "AND (tc.campus_id IS NULL OR c.active = 1) "
                    "ORDER BY campus_name, tc.name",
                    tuple(target_ids),
                )
        else:
            rows = fetch_all(
                cursor,
                "SELECT tc.id, tc.target_type, tc.campus_id, tc.is_central, "
                "c.name AS campus_name, tc.name FROM target_catalog tc "
                "LEFT JOIN campuses c ON c.id = tc.campus_id "
                "WHERE tc.active = 1 AND (tc.campus_id IS NULL OR c.active = 1) "
                "ORDER BY campus_name, tc.name",
            )
        cursor.close()
    return jsonify(items=rows)


@bp.get("/api/admin/users")
@require_role("admin")
def list_users():
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        rows = fetch_all(
            cursor,
            "SELECT u.id, u.first_name, u.last_name, u.email, u.role, u.campus_id, "
            "u.position_role, NULL AS office_unit_code, u.years_of_service, "
            "u.is_central_staff, u.active, c.name AS campus_name, "
            "GROUP_CONCAT(tc.name ORDER BY tc.name SEPARATOR ', ') AS office_unit_name "
            "FROM users u LEFT JOIN campuses c ON c.id = u.campus_id "
            "LEFT JOIN user_office_assignments ua ON ua.user_id = u.id "
            "LEFT JOIN target_catalog tc ON tc.id = ua.target_id "
            "GROUP BY u.id, c.name ORDER BY u.last_name, u.first_name",
        )
        cursor.close()
    return jsonify(items=rows)


@bp.post("/api/admin/users")
@require_role("admin")
def create_user():
    payload = _json_body()
    email = payload.get("email")
    password = payload.get("password")
    role = payload.get("role")
    first_name = str(payload.get("first_name", "")).strip()
    last_name = str(payload.get("last_name", "")).strip()

    if not first_name or len(first_name) > 100:
        raise ApiError("A valid first name is required.")
    if not last_name or len(last_name) > 100:
        raise ApiError("A valid last name is required.")
    if not isinstance(email, str) or len(email.strip()) > 190 or "@" not in email:
        raise ApiError("A valid email is required.")
    if not isinstance(password, str) or len(password) < 12:
        raise ApiError("Password must contain at least 12 characters.")

    # Super admin is a singleton and cannot be created through this endpoint.
    if role == "super_admin":
        raise ApiError("A super admin account already exists and cannot be created.", 409)
    if not isinstance(role, str) or role != "admin":
        raise ApiError("Only admin accounts can be created here.", 409)

    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "INSERT INTO users (first_name, last_name, email, password_hash, role, active) "
            "VALUES (%s, %s, %s, %s, 'admin', 1)",
            (first_name, last_name, email.strip().lower(), generate_password_hash(password)),
        )
        user_id = cursor.lastrowid
        _audit(cursor, request_user(), "create", "user", user_id)
        conn.commit()
        cursor.close()
    return jsonify(id=user_id), 201


@bp.patch("/api/admin/users/<int:user_id>")
@require_role("admin")
def update_user(user_id: int):
    payload = _json_body()
    actor = request_user()
    if set(payload) != {"active"}:
        raise ApiError("Only account active status can be changed here.")
    active = _bool_value(payload.get("active"), "active")
    if user_id == actor["id"] and not active:
        raise ApiError("You cannot deactivate your own account.")
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        existing = fetch_one(
            cursor,
            "SELECT id, role, active FROM users WHERE id = %s",
            (user_id,),
        )
        if not existing:
            raise ApiError("User not found.", 404)
        if existing["role"] == "super_admin" and not active:
            raise ApiError("The super admin account cannot be deactivated.", 409)
        cursor.execute("UPDATE users SET active = %s WHERE id = %s", (active, user_id))
        if existing["role"] == "evaluator" and bool(existing["active"]) != active:
            _audit(
                cursor,
                actor,
                "enable" if active else "disable",
                "evaluator_response_access",
                user_id,
            )
        conn.commit()
        cursor.close()
    return jsonify(status="ok")


@bp.delete("/api/admin/users/<int:user_id>")
@require_role("admin")
def delete_user(user_id: int):
    actor = request_user()
    if user_id == actor["id"]:
        raise ApiError("You cannot delete your own account.", 409)

    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        conn.start_transaction()
        try:
            user = fetch_one(
                cursor,
                "SELECT id, role FROM users WHERE id = %s FOR UPDATE",
                (user_id,),
            )
            if not user:
                raise ApiError("User not found.", 404)
            if user["role"] != "evaluator":
                raise ApiError("Only evaluator accounts can be deleted.", 409)

            submissions = fetch_all(
                cursor,
                "SELECT submission_token FROM participation WHERE user_id = %s FOR UPDATE",
                (user_id,),
            )
            for submission in submissions:
                _retract_submission(cursor, submission["submission_token"])

            cursor.execute("DELETE FROM users WHERE id = %s", (user_id,))
            _audit(cursor, actor, "delete", "user", user_id)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
    return jsonify(status="deleted")


@bp.get("/api/admin/surveys")
@require_role()
def list_surveys():
    if request_user()["role"] not in {"admin", "super_admin"}:
        raise ApiError("You do not have permission to access this resource.", 403)
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        rows = fetch_all(cursor, "SELECT id, title, description, version, status FROM surveys ORDER BY id DESC")
        cursor.close()
    return jsonify(items=rows)


@bp.post("/api/admin/surveys")
@require_role("super_admin")
def create_survey():
    payload = _json_body()
    title = str(payload.get("title", "")).strip()
    description = str(payload.get("description", "")).strip() or None
    sections = validate_survey_payload(payload.get("sections"))
    if not title or len(title) > 200:
        raise ApiError("A survey title is required.")
    with connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO surveys (title, description) VALUES (%s, %s)",
            (title, description),
        )
        survey_id = cursor.lastrowid
        _insert_survey_content(cursor, survey_id, sections)
        conn.commit()
        cursor.close()
    return jsonify(id=survey_id), 201


@bp.get("/api/admin/surveys/<int:survey_id>")
@require_role("super_admin")
def get_survey(survey_id: int):
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        survey = _load_survey(cursor, survey_id, include_scoring=True)
        cursor.close()
    return jsonify(survey)


@bp.put("/api/admin/surveys/<int:survey_id>")
@require_role("super_admin")
def update_survey(survey_id: int):
    payload = _json_body()
    title = str(payload.get("title", "")).strip()
    sections = validate_survey_payload(payload.get("sections"))
    if not title or len(title) > 200:
        raise ApiError("A survey title is required.")
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        survey = fetch_one(cursor, "SELECT id, status FROM surveys WHERE id = %s FOR UPDATE", (survey_id,))
        if not survey:
            raise ApiError("Survey not found.", 404)
        cursor.execute(
            "UPDATE surveys SET title = %s, description = %s WHERE id = %s",
            (title, str(payload.get("description", "")).strip() or None, survey_id),
        )
        _update_survey_content(cursor, survey_id, sections)
        conn.commit()
        cursor.close()
    return jsonify(status="updated")


@bp.delete("/api/admin/surveys/<int:survey_id>")
@require_role("super_admin")
def delete_survey(survey_id: int):
    actor = request_user()
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            survey = fetch_one(
                cursor,
                "SELECT id FROM surveys WHERE id = %s FOR UPDATE",
                (survey_id,),
            )
            if not survey:
                raise ApiError("Survey not found.", 404)

            cycle = fetch_one(
                cursor,
                "SELECT id FROM eval_cycles WHERE survey_id = %s LIMIT 1",
                (survey_id,),
            )
            if cycle:
                raise ApiError("A survey used by an evaluation cycle cannot be deleted.", 409)

            cursor.execute("DELETE FROM surveys WHERE id = %s", (survey_id,))
            _audit(cursor, actor, "delete", "survey", survey_id)
            conn.commit()
        except mysql.connector.IntegrityError as error:
            conn.rollback()
            if error.errno == 1451:
                raise ApiError(
                    "This survey is still referenced by an evaluation cycle and cannot be deleted.",
                    409,
                ) from None
            raise
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
    return jsonify(status="deleted")


@bp.post("/api/admin/surveys/<int:survey_id>/publish")
@require_role("super_admin")
def publish_survey(survey_id: int):
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        survey = fetch_one(cursor, "SELECT id, status FROM surveys WHERE id = %s", (survey_id,))
        if not survey:
            raise ApiError("Survey not found.", 404)
        if survey["status"] != "draft":
            raise ApiError("Only draft surveys can be published.", 409)
        question = fetch_one(cursor, "SELECT COUNT(*) AS total FROM questions WHERE survey_id = %s AND is_archived = 0", (survey_id,))
        if question["total"] == 0:
            raise ApiError("Add at least one question before publishing.")
        cursor.execute("UPDATE surveys SET status = 'published' WHERE id = %s", (survey_id,))
        conn.commit()
        cursor.close()
    return jsonify(status="published")


@bp.post("/api/admin/surveys/<int:survey_id>/clone")
@require_role("super_admin")
def clone_survey(survey_id: int):
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        original = fetch_one(cursor, "SELECT * FROM surveys WHERE id = %s", (survey_id,))
        if not original:
            raise ApiError("Survey not found.", 404)
        new_version = fetch_one(
            cursor,
            "SELECT COALESCE(MAX(version), 0) + 1 AS version FROM surveys WHERE title = %s",
            (original["title"],),
        )["version"]
        cursor.execute(
            "INSERT INTO surveys (title, description, version, status) "
            "VALUES (%s, %s, %s, 'draft')",
            (original["title"], original["description"], new_version),
        )
        new_id = cursor.lastrowid
        content = _load_survey(cursor, survey_id, include_scoring=True)
        sections = [
            {
                "title": section["title"],
                "questions": [
                    {
                        "text": question["question_text"],
                        "type": question["type"],
                        "required": bool(question["required"]),
                        "options": [
                            {"label": option["label"], "points": option["points"]}
                            for option in question["options"]
                        ],
                        "score_weight": question["score_weight"],
                        "scale_min": question["scale_min"] or 1,
                        "scale_max": question["scale_max"] or 5,
                        "min_label": question["min_label"],
                        "max_label": question["max_label"],
                    }
                    for question in section["questions"]
                ],
            }
            for section in content["sections"]
        ]
        _insert_survey_content(cursor, new_id, sections)
        conn.commit()
        cursor.close()
    return jsonify(id=new_id, version=new_version), 201


@bp.get("/api/admin/cycles")
@require_role()
def list_cycles():
    actor = request_user()
    if actor["role"] not in {"admin", "super_admin"}:
        raise ApiError("You do not have permission to access this resource.", 403)
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        rows = fetch_all(
            cursor,
            "SELECT c.id, c.survey_id, c.target_type, c.title AS name, c.opens_at, c.closes_at, c.status, "
            "c.min_completion_pct, c.allow_same_campus, s.title AS survey_title "
            "FROM eval_cycles c JOIN surveys s ON s.id = c.survey_id ORDER BY c.id DESC",
        )
        for row in rows:
            row["target_ids"] = [
                target["target_id"]
                for target in fetch_all(cursor, "SELECT target_id FROM cycle_targets WHERE cycle_id = %s", (row["id"],))
            ]
        cursor.close()
    return jsonify(items=rows)


@bp.post("/api/admin/cycles")
@require_role("super_admin")
def create_cycle():
    payload = _json_body()
    survey_id = _positive_id(payload.get("survey_id"), "survey_id")
    name = str(payload.get("name", "")).strip()
    opens_at = _date_value(payload.get("opens_at"), "opens_at")
    closes_at = _date_value(payload.get("closes_at"), "closes_at")
    if not name or len(name) > 150 or closes_at <= opens_at:
        raise ApiError("Provide a cycle name and a valid time window.")
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        survey = fetch_one(cursor, "SELECT id, status FROM surveys WHERE id = %s FOR UPDATE", (survey_id,))
        if not survey or survey["status"] != "published":
            raise ApiError("Choose a published survey.", 409)
        allow_same = _bool_value(payload.get("allow_same_campus", True), "allow_same_campus")
        cursor.execute(
            "INSERT INTO eval_cycles (survey_id, target_type, title, opens_at, closes_at, allow_same_campus) "
            "VALUES (%s, 'all', %s, %s, %s, %s)",
            (survey_id, name, opens_at, closes_at, allow_same),
        )
        cycle_id = cursor.lastrowid
        _insert_all_cycle_targets(cursor, cycle_id)
        _insert_default_rules(cursor, cycle_id, allow_same)
        conn.commit()
        cursor.close()
    return jsonify(id=cycle_id), 201


@bp.patch("/api/admin/cycles/<int:cycle_id>/scoring")
@require_role("super_admin")
def update_cycle_scoring(cycle_id: int):
    percentage = completion_percentage(_json_body().get("min_completion_pct"))
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        if not fetch_one(cursor, "SELECT id FROM eval_cycles WHERE id = %s FOR UPDATE", (cycle_id,)):
            raise ApiError("Cycle not found.", 404)
        cursor.execute("UPDATE eval_cycles SET min_completion_pct = %s WHERE id = %s", (percentage, cycle_id))
        _audit(cursor, request_user(), "update_scoring", "cycle", cycle_id)
        conn.commit()
        cursor.close()
    return jsonify(min_completion_pct=float(percentage))


@bp.patch("/api/admin/cycles/<int:cycle_id>/schedule")
@require_role("super_admin")
def update_cycle_schedule(cycle_id: int):
    payload = _json_body()
    changes = {
        field: _date_value(payload[field], field).replace(microsecond=0)
        for field in ("opens_at", "closes_at")
        if field in payload
    }
    if not changes:
        raise ApiError("Provide an opening or closing date.")
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        cycle = fetch_one(
            cursor,
            "SELECT status, opens_at, closes_at FROM eval_cycles WHERE id = %s FOR UPDATE",
            (cycle_id,),
        )
        if not cycle:
            raise ApiError("Cycle not found.", 404)
        if cycle["status"] not in {"draft", "open"}:
            raise ApiError("Closed cycles cannot be rescheduled.", 409)
        opens_at = changes.get("opens_at", cycle["opens_at"])
        closes_at = changes.get("closes_at", cycle["closes_at"])
        if closes_at <= opens_at:
            raise ApiError("The closing time must be after the opening time.")
        now = _utcnow_naive()
        if cycle["status"] == "open":
            if cycle["opens_at"] <= now and opens_at != cycle["opens_at"]:
                raise ApiError("The opening time is locked once evaluations can begin.", 409)
            if closes_at <= now:
                raise ApiError("Choose a future closing time for an open cycle.", 409)
        cursor.execute(
            "UPDATE eval_cycles SET opens_at = %s, closes_at = %s WHERE id = %s",
            (opens_at, closes_at, cycle_id),
        )
        _audit(cursor, request_user(), "update_schedule", "cycle", cycle_id)
        conn.commit()
        cursor.close()
    return jsonify(
        opens_at=opens_at.replace(tzinfo=timezone.utc).isoformat(),
        closes_at=closes_at.replace(tzinfo=timezone.utc).isoformat(),
    )


@bp.put("/api/admin/cycles/<int:cycle_id>/rules")
@require_role("super_admin")
def update_cycle_rules(cycle_id: int):
    payload = _json_body()
    rules = payload.get("rules")
    if not isinstance(rules, list) or not rules:
        raise ApiError("Provide at least one eligibility rule.")
    clean = []
    for rule in rules:
        if not isinstance(rule, dict) or rule.get("effect") not in {"allow", "deny"}:
            raise ApiError("Each rule needs an allow or deny effect.")
        if "evaluator_group" in rule:
            raise ApiError("Evaluator groups are no longer supported in eligibility rules.")
        target_central = rule.get("require_target_central", rule.get("target_is_central"))
        same_campus = rule.get("require_same_campus", rule.get("same_campus"))
        for key, value in (
            ("evaluator_is_central", rule.get("evaluator_is_central")),
            ("require_target_central", target_central),
            ("require_same_campus", same_campus),
        ):
            if value is not None:
                _bool_value(value, key)
        clean.append(
            (
                rule.get("evaluator_is_central"),
                target_central,
                same_campus,
                rule["effect"],
            )
        )
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        cycle = fetch_one(cursor, "SELECT status FROM eval_cycles WHERE id = %s", (cycle_id,))
        if not cycle:
            raise ApiError("Cycle not found.", 404)
        if cycle["status"] != "draft":
            raise ApiError("Eligibility rules are locked once a cycle is opened.", 409)
        cursor.execute("DELETE FROM eligibility_rules WHERE cycle_id = %s", (cycle_id,))
        cursor.executemany(
            "INSERT INTO eligibility_rules "
            "(cycle_id, evaluator_is_central, require_target_central, require_same_campus, action) "
            "VALUES (%s, %s, %s, %s, %s)",
            [(cycle_id, *rule) for rule in clean],
        )
        conn.commit()
        cursor.close()
    return jsonify(status="ok")


@bp.post("/api/admin/cycles/<int:cycle_id>/open")
@require_role("super_admin")
def open_cycle(cycle_id: int):
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        cycle = fetch_one(
            cursor,
            "SELECT c.status, c.survey_id, c.closes_at, s.status AS survey_status, "
            "(SELECT COUNT(*) FROM cycle_targets WHERE cycle_id = c.id) AS target_count "
            "FROM eval_cycles c JOIN surveys s ON s.id = c.survey_id WHERE c.id = %s FOR UPDATE",
            (cycle_id,),
        )
        if not cycle:
            raise ApiError("Cycle not found.", 404)
        if cycle["status"] != "draft" or cycle["survey_status"] != "published" or not cycle["target_count"]:
            raise ApiError("Cycle needs a published survey and at least one target.", 409)
        if cycle["closes_at"] <= _utcnow_naive():
            raise ApiError("A cycle whose close time has passed cannot be opened.", 409)
        cursor.execute("UPDATE eval_cycles SET status = 'open' WHERE id = %s", (cycle_id,))
        conn.commit()
        cursor.close()
    return jsonify(status="open")


@bp.post("/api/admin/cycles/<int:cycle_id>/close")
@require_role("super_admin")
def close_cycle(cycle_id: int):
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        cycle = fetch_one(cursor, "SELECT status, closes_at FROM eval_cycles WHERE id = %s FOR UPDATE", (cycle_id,))
        if not cycle:
            raise ApiError("Cycle not found.", 404)
        if cycle["status"] != "open":
            raise ApiError("Only open cycles can be closed.", 409)
        if cycle["closes_at"] > _utcnow_naive():
            raise ApiError("A cycle cannot be closed before its scheduled close time.", 409)
        cursor.execute("UPDATE eval_cycles SET status = 'closed' WHERE id = %s", (cycle_id,))
        conn.commit()
        cursor.close()
    return jsonify(status="closed")


@bp.get("/api/admin/participation")
@require_role("admin")
def participation_report():
    cycle_id = _positive_id(request.args.get("cycle_id"), "cycle_id")
    actor = request_user()
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        cycle = fetch_one(cursor, "SELECT id, title AS name, status FROM eval_cycles WHERE id = %s", (cycle_id,))
        if not cycle:
            raise ApiError("Cycle not found.", 404)
        _audit(cursor, actor, "view", "participation", cycle_id)
        targets = fetch_all(
            cursor,
            "SELECT t.id, t.target_type, tc.campus_id, t.is_central, tc.name AS target_name, "
            "CASE WHEN t.target_type = 'office' THEN tc.name ELSE NULL END AS target_office, "
            "COALESCE(pc.submitted, 0) AS submitted "
            "FROM cycle_targets ct JOIN targets t ON t.id = ct.target_id "
            "JOIN target_catalog tc ON tc.id = t.id "
            "LEFT JOIN participation_counts pc ON pc.cycle_id = ct.cycle_id AND pc.target_id = t.id "
            "LEFT JOIN campuses c ON c.id = tc.campus_id "
            "WHERE ct.cycle_id = %s ORDER BY target_name",
            (cycle_id,),
        )
        evaluator_offices = fetch_all(
            cursor,
            "SELECT DISTINCT p.target_id, assigned_target.name AS office_name "
            "FROM participation p "
            "JOIN user_office_assignments ua ON ua.user_id = p.user_id "
            "JOIN target_catalog assigned_target ON assigned_target.id = ua.target_id "
            "WHERE p.cycle_id = %s ORDER BY p.target_id, assigned_target.name",
            (cycle_id,),
        )
        offices_by_target: dict[int, set[str]] = {}
        for assignment in evaluator_offices:
            offices_by_target.setdefault(assignment["target_id"], set()).add(assignment["office_name"])
        evaluators = fetch_all(
            cursor,
            "SELECT id FROM users WHERE role = 'evaluator' AND active = 1",
        )
        for target in targets:
            target["evaluator_offices"] = sorted(offices_by_target.get(target["id"], set()))
            target["eligible"] = len(evaluators)
            target["percent"] = round(target["submitted"] * 100 / target["eligible"]) if target["eligible"] else 0
        conn.commit()
        cursor.close()
    return jsonify(cycle=cycle, items=targets)


@bp.get("/api/admin/standing")
@require_role("super_admin")
def office_standing():
    actor = request_user()

    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        cycles = fetch_all(
            cursor,
            "SELECT id, title AS name, survey_id, status, opens_at, closes_at, min_completion_pct "
            "FROM eval_cycles WHERE status IN ('open', 'closed') "
            "ORDER BY opens_at DESC, id DESC",
        )
        cycles = [
            cycle
            for cycle in cycles
            if cycle["status"] == "closed" or _cycle_is_open(cycle)
        ]
        if not cycles:
            cursor.close()
            return jsonify(role=actor["role"], cycles=[], selected_cycle_id=None, items=[])

        requested_cycle_id = request.args.get("cycle_id")
        if requested_cycle_id:
            selected_cycle_id = _positive_id(requested_cycle_id, "cycle_id")
            cycle = next((item for item in cycles if item["id"] == selected_cycle_id), None)
            if not cycle:
                raise ApiError("Cycle not found or not available.", 404)
        else:
            cycle = next((item for item in cycles if item["status"] == "open"), cycles[0])

        cycle_options = [
            {"id": item["id"], "name": item["name"], "status": item["status"]}
            for item in cycles
        ]
        survey = _load_survey(cursor, cycle["survey_id"], include_scoring=True)
        targets = fetch_all(
            cursor,
            "SELECT t.id AS target_id, tc.name AS target_name, tc.target_type, "
            "tc.campus_id, t.is_central, c.name AS campus_name "
            "FROM cycle_targets ct JOIN targets t ON t.id = ct.target_id "
            "JOIN target_catalog tc ON tc.id = t.id "
            "LEFT JOIN campuses c ON c.id = tc.campus_id "
            "WHERE ct.cycle_id = %s AND t.active = 1 "
            "AND (tc.campus_id IS NULL OR c.active = 1) ORDER BY tc.name",
            (cycle["id"],),
        )

        items = []
        for target in targets:
            report = compute_target_results(
                cursor, cycle["id"], target["target_id"], cycle=cycle, survey=survey, include_comments=False,
            )
            items.append({
                **target,
                **_result_metadata(report),
                "office_mean_score": report["weighted_mean"],
                "response_count": report["valid_count"],
                "section_means": _result_section_means(report),
                "evaluator_means": [
                    {"evaluator_number": number, "mean_score": row["mean_score"]}
                    for number, row in enumerate(report["individual_responses"], start=1)
                ],
            })

        _audit(cursor, actor, "view", "office_standing", cycle["id"])
        conn.commit()
        cursor.close()

    return jsonify(
        role=actor["role"],
        cycles=cycle_options,
        selected_cycle_id=cycle["id"],
        items=items,
    )


@bp.get("/api/admin/submissions")
@require_role("admin")
def list_submissions():
    cycle_id = _positive_id(request.args.get("cycle_id"), "cycle_id")
    target_id = _positive_id(request.args.get("target_id"), "target_id")
    actor = request_user()
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        cycle = fetch_one(
            cursor,
            "SELECT id, status FROM eval_cycles WHERE id = %s",
            (cycle_id,),
        )
        if not cycle or cycle["status"] not in {"open", "closed"}:
            raise ApiError("Submissions are available only for open or closed cycles.", 409)
        if not _load_cycle_target(cursor, cycle_id, target_id):
            raise ApiError("Target not found in this cycle.", 404)

        rows = fetch_all(
            cursor,
            "SELECT p.id IS NOT NULL AS submitted, u.id AS evaluator_id, "
            "p.response_enabled, "
            "CONCAT_WS(' ', u.first_name, u.last_name) AS evaluator_name "
            "FROM users u "
            "LEFT JOIN participation p ON p.user_id = u.id AND p.cycle_id = %s AND p.target_id = %s "
            "JOIN targets t ON t.id = %s "
            "LEFT JOIN offices o ON t.office_id = o.id "
            "WHERE u.role = 'evaluator' AND (p.id IS NOT NULL OR "
            "(u.active = 1 AND (o.id IS NULL OR FIND_IN_SET(u.position_role, o.evaluator_roles)))) "
            "ORDER BY p.id IS NULL, u.last_name, u.first_name",
            (cycle_id, target_id, target_id),
        )
        items = [
            {
                "evaluator_id": row["evaluator_id"],
                "evaluator_name": row["evaluator_name"],
                "submitted": bool(row["submitted"]),
                "response_enabled": bool(row["response_enabled"]) if row["submitted"] else False,
            }
            for row in rows
        ]
        _audit(cursor, actor, "view", "submission_list", f"{cycle_id}:{target_id}")
        conn.commit()
        cursor.close()

    return jsonify(items=items)


@bp.patch("/api/admin/submissions/response-status")
@require_role("admin")
def update_evaluator_response_status():
    payload = _json_body()
    if set(payload) != {"cycle_id", "target_id", "evaluator_id", "enabled"}:
        raise ApiError("Provide cycle_id, target_id, evaluator_id, and enabled.")
    cycle_id = _positive_id(payload.get("cycle_id"), "cycle_id")
    target_id = _positive_id(payload.get("target_id"), "target_id")
    evaluator_id = _positive_id(payload.get("evaluator_id"), "evaluator_id")
    enabled = _bool_value(payload.get("enabled"), "enabled")
    actor = request_user()

    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        conn.start_transaction()
        try:
            cycle = fetch_one(
                cursor,
                "SELECT id, status FROM eval_cycles WHERE id = %s",
                (cycle_id,),
            )
            if not cycle or cycle["status"] not in {"open", "closed"}:
                raise ApiError("Responses can be managed only for open or closed cycles.", 409)
            if not _load_cycle_target(cursor, cycle_id, target_id):
                raise ApiError("Target not found in this cycle.", 404)

            response = fetch_one(
                cursor,
                "SELECT p.id, p.response_enabled FROM participation p "
                "JOIN users u ON u.id = p.user_id AND u.role = 'evaluator' "
                "WHERE p.user_id = %s AND p.cycle_id = %s AND p.target_id = %s FOR UPDATE",
                (evaluator_id, cycle_id, target_id),
            )
            if not response:
                raise ApiError("Submitted evaluator response not found.", 404)

            if bool(response["response_enabled"]) != enabled:
                cursor.execute(
                    "UPDATE participation SET response_enabled = %s WHERE id = %s",
                    (enabled, response["id"]),
                )
                _audit(
                    cursor,
                    actor,
                    "enable" if enabled else "disable",
                    "evaluator_response",
                    f"{evaluator_id}:{cycle_id}:{target_id}",
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    return jsonify(enabled=enabled)


@bp.get("/api/admin/super-admin/submissions")
@require_role("super_admin")
def list_super_admin_submissions():
    cycle_id = _positive_id(request.args.get("cycle_id"), "cycle_id")
    target_id = _positive_id(request.args.get("target_id"), "target_id")
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        cycle = load_result_cycle(cursor, cycle_id)
        if not _load_cycle_target(cursor, cycle_id, target_id):
            raise ApiError("Target not found in this cycle.", 404)
        report = compute_target_results(cursor, cycle_id, target_id, cycle=cycle, include_comments=False)
        items = [
            {
                "evaluator_number": number,
                "submitted": True,
                "response_enabled": True,
                "total_score": None,
                "mean_score": row["mean_score"],
            }
            for number, row in enumerate(report["individual_responses"], start=1)
        ]
        _audit(cursor, request_user(), "view", "submission_list", f"{cycle_id}:{target_id}")
        conn.commit()
        cursor.close()
    return jsonify(
        **_result_metadata(report),
        items=items, office_mean=report["weighted_mean"], section_means=_result_section_means(report),
        module_means=report["module_scores"], module_eligible_counts=report["module_eligible_counts"],
        module_contributions=report["module_contributions"],
        office_performance_percentage=report["office_performance_percentage"],
    )


@bp.get("/api/admin/super-admin/comments")
@require_role("super_admin")
def super_admin_office_comments():
    cycle_id = _positive_id(request.args.get("cycle_id"), "cycle_id")
    target_id = _positive_id(request.args.get("target_id"), "target_id")
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        cycle = load_result_cycle(cursor, cycle_id)
        if not _load_cycle_target(cursor, cycle_id, target_id):
            raise ApiError("Target not found in this cycle.", 404)
        report = compute_target_results(cursor, cycle_id, target_id, cycle=cycle)
        items = [
            {"question": row["question"], "body": row["body"]}
            for row in _result_comments(report)
        ]
        _audit(cursor, request_user(), "view", "office_comments", f"{cycle_id}:{target_id}")
        conn.commit()
        cursor.close()
    return jsonify(items=items, **_result_metadata(report))


@bp.post("/api/admin/submissions/review")
@require_role("super_admin")
def review_submission():
    try:
        token = str(uuid.UUID(_json_body().get("submission_token", "")))
    except (AttributeError, TypeError, ValueError):
        raise ApiError("Submission not found.", 404) from None

    link = response_link(token)
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        submission = fetch_one(
            cursor,
            "SELECT cycle_id, target_id FROM evaluator_response_scores WHERE score_link_token = %s",
            (link,),
        )
        if not submission:
            raise ApiError("Submission not found.", 404)
        cycle_id, target_id = submission["cycle_id"], submission["target_id"]
        report = compute_target_results(cursor, cycle_id, target_id, submission_link=link)
        if report["status"] == "released" and not report["individual_responses"] and not report["comments"]:
            raise ApiError("Submission not found.", 404)
        answers = next((row["answers"] for row in report["individual_responses"]), [])
        comments = [
            {
                "id": row["id"], "question_id": row["question_id"], "question": row["question"],
                "comment_text": row["body"], "status": row["status"],
            }
            for row in _result_comments(report)
        ]
        _audit(cursor, request_user(), "view", "submission_review", f"{cycle_id}:{target_id}")
        conn.commit()
        cursor.close()
    return jsonify(answers=answers, comments=comments, status=report["status"])


@bp.delete("/api/admin/submissions")

@require_role("admin")

def delete_submission():

    payload = _json_body()

    try:

        submission_token = str(uuid.UUID(payload.get("submission_token", "")))

    except (AttributeError, TypeError, ValueError):

        raise ApiError("Submission not found.", 404) from None

    actor = request_user()

    with connection() as conn:

        cursor = conn.cursor(dictionary=True)

        conn.start_transaction()

        try:

            submission = fetch_one(

                cursor,

                "SELECT cycle_id, target_id FROM participation "

                "WHERE submission_token = %s FOR UPDATE",

                (submission_token,),

            )

            if not submission:

                raise ApiError("Submission not found.", 404)

            _retract_submission(cursor, submission_token)

            _audit(cursor, actor, "delete", "submission", f"{submission['cycle_id']}:{submission['target_id']}")

            conn.commit()

        except Exception:

            conn.rollback()

            raise

        finally:

            cursor.close()

    return jsonify(status="deleted")





@bp.get("/api/admin/results/options")
@require_role("super_admin")
def results_options():
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        cycles = _result_cycles(cursor)
        for cycle in cycles:
            cycle["target_ids"] = [
                target["target_id"]
                for target in fetch_all(
                    cursor,
                    "SELECT target_id FROM cycle_targets WHERE cycle_id = %s",
                    (cycle["id"],),
                )
            ]
        target_ids = sorted(
            {target_id for cycle in cycles for target_id in cycle["target_ids"]}
        )
        targets = []
        if target_ids:
            placeholders = ", ".join(["%s"] * len(target_ids))
            targets = fetch_all(
                cursor,
                "SELECT tc.id, tc.name, tc.target_type, tc.campus_id, "
                "tc.is_central, c.name AS campus_name, t.office_head_name "
                "FROM target_catalog tc JOIN targets t ON t.id = tc.id "
                "LEFT JOIN campuses c ON c.id = tc.campus_id "
                f"WHERE tc.id IN ({placeholders}) AND tc.active = 1 "
                "AND (tc.campus_id IS NULL OR c.active = 1) ORDER BY tc.name",
                tuple(target_ids),
            )
        available_ids = {target["id"] for target in targets}
        for cycle in cycles:
            cycle["target_ids"] = [
                target_id
                for target_id in cycle["target_ids"]
                if target_id in available_ids
            ]
        cursor.close()
    return jsonify(cycles=cycles, targets=targets)


@bp.get("/api/admin/results")
@require_role("super_admin")
def results():
    cycle_id = _positive_id(request.args.get("cycle_id"), "cycle_id")
    target_id = _positive_id(request.args.get("target_id"), "target_id")
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        cycle = load_result_cycle(cursor, cycle_id)
        target = _load_cycle_target(cursor, cycle_id, target_id)
        if not target:
            raise ApiError("Target not found in this cycle.", 404)
        report = compute_target_results(cursor, cycle_id, target_id, cycle=cycle)
        released = report["status"] == "released"
        _audit(
            cursor, request_user(), "view" if released else "view_suppressed",
            "results", f"{cycle_id}:{target_id}",
        )
        conn.commit()
        cursor.close()
    report["comments"] = [
        {"question": row["question"], "body": row["body"]}
        for row in _result_comments(report)
    ]
    return jsonify(
        **report, released=released, response_count=report["valid_count"],
        cycle={"id": cycle_id, "name": cycle["name"]},
        target={"id": target_id, "name": target["target_name"]},
    )


@bp.get("/api/admin/comments")
@require_role("admin")
def list_comments():
    cycle_id = _positive_id(request.args.get("cycle_id"), "cycle_id")
    target_id = _positive_id(request.args.get("target_id"), "target_id")
    status = request.args.get("status", "pending")
    if status not in {"pending", "approved", "hidden"}:
        raise ApiError("Invalid comment status.")
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        cycle = load_result_cycle(cursor, cycle_id)
        if not _load_cycle_target(cursor, cycle_id, target_id):
            raise ApiError("Target not found in this cycle.", 404)
        report = compute_target_results(cursor, cycle_id, target_id, cycle=cycle)
        _audit(cursor, request_user(), "view", "comments", f"{cycle_id}:{target_id}:{status}")
        conn.commit()
        cursor.close()
    return jsonify(items=_result_comments(report, status=status, include_hidden=True), status=report["status"])


@bp.post("/api/admin/comments/<int:comment_id>/moderate")
@require_role("admin")
def moderate_comment(comment_id: int):
    payload = _json_body()
    status = payload.get("status")
    if status not in {"approved", "hidden"}:
        raise ApiError("Comment status must be approved or hidden.")
    actor = request_user()
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        comment = fetch_one(
            cursor,
            "SELECT cm.id, cm.cycle_id, cm.target_id, cm.question_id, c.status AS cycle_status, "
            "c.opens_at, c.closes_at "
            "FROM comments cm JOIN eval_cycles c ON c.id = cm.cycle_id WHERE cm.id = %s",
            (comment_id,),
        )
        if not comment:
            raise ApiError("Comment not found.", 404)
        cycle = {
            "status": comment["cycle_status"],
            "opens_at": comment["opens_at"],
            "closes_at": comment["closes_at"],
        }
        if not (_cycle_is_open(cycle) or _cycle_is_closed(cycle)):
            raise ApiError("Comments can be moderated only while a cycle is open or after it closes.", 409)
        cursor.execute("UPDATE comments SET status = %s WHERE id = %s", (status, comment_id))
        _audit(cursor, actor, status, "comment", comment_id)
        conn.commit()
        cursor.close()
    return jsonify(status=status)


@bp.get("/api/admin/audit-log")
@require_role("admin")
def audit_log():
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        rows = fetch_all(
            cursor,
            "SELECT l.id, u.email AS admin_email, l.action, "
            "CASE WHEN l.entity IN ('evaluator_response_access', 'evaluator_response') "
            "THEN CONCAT_WS(' ', subject.first_name, subject.last_name) ELSE NULL END AS evaluator_name, "
            "CASE WHEN l.entity = 'evaluator_response' "
            "THEN CONCAT_WS(' / ', cycle.title, target.name) ELSE NULL END AS evaluator_context, "
            "CASE WHEN l.entity = 'evaluator_response' THEN 'score' "
            "WHEN l.entity = 'evaluator_response_access' THEN 'access' ELSE NULL END AS event_type, "
            "l.created_at "
            "FROM admin_audit_log l JOIN users u ON u.id = l.admin_id "
            "LEFT JOIN users subject ON l.entity IN ('evaluator_response_access', 'evaluator_response') "
            "AND subject.id = CAST(SUBSTRING_INDEX(l.entity_id, ':', 1) AS UNSIGNED) "
            "LEFT JOIN eval_cycles cycle ON l.entity = 'evaluator_response' "
            "AND cycle.id = CAST(SUBSTRING_INDEX(SUBSTRING_INDEX(l.entity_id, ':', 2), ':', -1) AS UNSIGNED) "
            "LEFT JOIN target_catalog target ON l.entity = 'evaluator_response' "
            "AND target.id = CAST(SUBSTRING_INDEX(l.entity_id, ':', -1) AS UNSIGNED) "
            "ORDER BY l.created_at DESC, l.id DESC LIMIT 500",
        )
        cursor.close()
    return jsonify(items=rows)

@bp.get("/api/admin/results/summary")
@require_role("super_admin")
def cycle_results_summary():
    cycle_id = _positive_id(request.args.get("cycle_id"), "cycle_id")
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        cycle = load_result_cycle(cursor, cycle_id)
        survey = _load_survey(cursor, cycle["survey_id"], include_scoring=True)
        targets = fetch_all(
            cursor,
            "SELECT tc.id, tc.name, tc.code, tc.target_type, c.name AS campus "
            "FROM cycle_targets ct JOIN target_catalog tc ON tc.id = ct.target_id "
            "LEFT JOIN campuses c ON c.id = tc.campus_id "
            "WHERE ct.cycle_id = %s ORDER BY tc.name, tc.id",
            (cycle_id,),
        )
        offices = []
        comment_count = 0
        valid_count = 0
        for target in targets:
            report = compute_target_results(cursor, cycle_id, target["id"], cycle=cycle, survey=survey)
            valid_count += report["valid_count"]
            comment_count += sum(row["status"] != "hidden" for row in report["comments"])
            offices.append({
                **target,
                **_result_metadata(report),
                "weighted_mean": report["weighted_mean"],
                "section_scores": report["section_scores"],
                "responses": [
                    {"role": "unspecified", "total": None, "mean": row["mean_score"]}
                    for row in report["individual_responses"]
                ],
            })
        _audit(cursor, request_user(), "view", "results_summary", str(cycle_id))
        conn.commit()
        cursor.close()
    return jsonify(
        cycle=cycle["name"], offices=offices, evaluator_count=None,
        valid_count=valid_count, comment_count=comment_count,
    )
