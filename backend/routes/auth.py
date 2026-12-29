import bcrypt
from fuzzywuzzy import fuzz
import re
from secrets import compare_digest, token_urlsafe
from flask import Blueprint, redirect

if __package__ and "." in __package__:
    from ..core import *
else:
    from core import *

bp = Blueprint("auth_api", __name__)

POSITION_ROLES = [
    {"value": "teaching_faculty", "label": "Teaching / Faculty"},
    {"value": "non_teaching_staff", "label": "Non-Teaching / Administrative Staff"},
    {"value": "student_leader", "label": "Student Leader / SSC & FLP Officials"},
    {"value": "campus_administrator_satellite_director", "label": "Campus Administrator / Satellite College Director"},
    {"value": "director", "label": "Director"},
    {"value": "vice_president", "label": "Vice President"},
    {"value": "head_of_office", "label": "Head of Office"},
]
POSITION_ROLE_CODES = tuple(option["value"] for option in POSITION_ROLES)

SERVICE_YEARS = [
    {"value": "lt_1", "label": "Less than 1 year"},
    {"value": "1_5", "label": "1–5 years"},
    {"value": "6_10", "label": "6–10 years"},
    {"value": "11_plus", "label": "11+ years"},
]
SERVICE_YEAR_CODES = {item["value"] for item in SERVICE_YEARS}

OFFICE_SOURCES = [
    ("vice_president", "vice_presidents", False, "vice_president_id"),
    ("campus_administrator", "campus_administrators", True, "campus_administrator_id"),
    ("satellite_college_director", "satellite_college_directors", True, "satellite_college_director_id"),
    ("rde_director", "rde_directors", False, "rde_director_id"),
    ("rde_center_director", "rde_center_directors", False, "rde_center_director_id"),
    ("director", "directors", False, "director_id"),
    ("office", "offices", False, "office_id"),
]

OFFICE_SECTION_LABELS = {
    "vice_president": "Vice President offices",
    "campus_administrator": "Campus Administrator",
    "satellite_college_director": "Satellite College Directors",
    "rde_director": "RDE Directors",
    "rde_center_director": "RDE Center",
    "director": "Director",
    "office": "Central Offices",
}

STUDENT_LEADER_DIRECTOR_CODES = {
    "STUDENT_AFFAIRS", "SPORTS", "CULTURAL",
    "DIR_SAS", "DIR_SPORTS", "DIR_CULTURAL",
}

STUDENT_CAPSU_EMAIL = re.compile(r"[^@\s]+@student\.capsu\.edu\.ph", re.IGNORECASE)


def _student_leader_office_allowed(target_type, code, campus_matches):
    if target_type in {"campus_administrator", "satellite_college_director"}:
        return campus_matches
    return target_type == "vice_president" or (
        target_type == "director" and code in STUDENT_LEADER_DIRECTOR_CODES
    )


def _password_matches(password_hash: str, password: str) -> bool:
    if password_hash.startswith(("$2a$", "$2b$", "$2y$")):
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("ascii"))
    return check_password_hash(password_hash, password)


def _start_evaluator_session(user_id):
    session.clear()
    session["user_id"] = user_id
    session.permanent = True


@bp.get("/api/auth/google/config")
def google_config():
    flow = request.args.get("flow")
    if flow not in {"login", "register", "report"}:
        flow = "login"
    destination = "report" if flow == "report" or request.args.get("next") == "report" else "evaluation"
    session["google_flow"] = flow
    session["google_destination"] = destination

    client_id = current_app.config["GOOGLE_CLIENT_ID"]
    if not client_id:
        return jsonify(client_id=None)
    pending = _pending_google_registration()
    if request.args.get("resume_registration") == "1" and pending:
        return jsonify(profile=_google_registration_profile(pending))
    nonce = session.get("google_nonce")
    if not nonce:
        nonce = token_urlsafe(32)
        session["google_nonce"] = nonce
    return jsonify(client_id=client_id, nonce=nonce)


def _pending_google_registration():
    pending = session.get("google_registration")
    if pending and pending["expires"] > datetime.now(timezone.utc).timestamp():
        return pending
    return None


def _google_registration_profile(identity):
    return {
        "status": "profile_required",
        "email": identity["email"],
        "first_name": identity.get("first_name", ""),
        "last_name": identity.get("last_name", ""),
    }


def _verify_google_credential(credential, client_id):
    from google.auth.exceptions import TransportError
    from google.auth.transport.requests import Request
    from google.oauth2.id_token import verify_oauth2_token

    try:
        return verify_oauth2_token(credential, Request(), client_id)
    except ValueError:
        raise ApiError("Google sign-in could not be verified. Try again.", 401) from None
    except TransportError:
        raise ApiError("Google sign-in is temporarily unavailable.", 503) from None


def _google_sign_in_result(credential):
    client_id = current_app.config["GOOGLE_CLIENT_ID"]
    if not client_id:
        raise ApiError("Google sign-in is unavailable.", 503)
    nonce = session.get("google_nonce")
    if not isinstance(credential, str) or not credential or not nonce:
        raise ApiError("Reload the page and try Google sign-in again.", 401)
    claims = _verify_google_credential(credential, client_id)
    if claims.get("nonce") != nonce:
        raise ApiError("Reload the page and try Google sign-in again.", 401)
    session.pop("google_nonce", None)
    raw_email = claims.get("email")
    email = raw_email.strip().lower() if isinstance(raw_email, str) else ""
    subject = claims.get("sub")
    if (
        claims.get("email_verified") is not True
        or claims.get("hd") not in {"capsu.edu.ph", "student.capsu.edu.ph"}
        or not (CAPSU_EMAIL.fullmatch(email) or STUDENT_CAPSU_EMAIL.fullmatch(email))
        or not isinstance(subject, str)
        or not 1 <= len(subject) <= 255
        or not subject.isascii()
    ):
        raise ApiError("Sign in with your CAPSU Google Workspace account.", 403)

    with connection("admin") as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            user = fetch_one(cursor, "SELECT id, role, active FROM users WHERE google_sub = %s", (subject,))
            if not user:
                user = fetch_one(
                    cursor, "SELECT id, role, active, google_sub FROM users WHERE email = %s", (email,)
                )
                if user:
                    if not user["active"] or user["role"] != "evaluator":
                        raise ApiError("Google sign-in is available for active evaluator accounts.", 403)
                    if user["google_sub"] or session.get("user_id") != user["id"]:
                        raise ApiError("Sign in with your portal password first, then return to registration to link Google.", 409)
                    cursor.execute(
                        "UPDATE users SET google_sub = %s WHERE id = %s AND google_sub IS NULL",
                        (subject, user["id"]),
                    )
                    if cursor.rowcount != 1:
                        raise ApiError("Google could not be linked to this account. Try again.", 409)
                    conn.commit()
        except mysql.connector.IntegrityError as error:
            conn.rollback()
            if error.errno == 1062:
                raise ApiError("That Google account is already linked.", 409) from None
            raise
        finally:
            cursor.close()

    if user:
        if not user["active"] or user["role"] != "evaluator":
            raise ApiError("Google sign-in is available for active evaluator accounts.", 403)
        _start_evaluator_session(user["id"])
        return {"status": "authenticated"}

    identity = {
        "sub": subject, "email": email,
        "first_name": claims.get("given_name", ""),
        "last_name": claims.get("family_name", ""),
        "expires": int(datetime.now(timezone.utc).timestamp()) + 600,
    }
    session["google_registration"] = identity
    return _google_registration_profile(identity)


@bp.post("/api/auth/google")
def google_sign_in():
    return jsonify(_google_sign_in_result(_json_body().get("credential")))


def _google_redirect_location(flow, destination, error=False):
    if flow == "report":
        path = "/report/"
    elif flow == "register":
        path = "/register/"
    else:
        path = "/"

    query = []
    if destination == "report" and path in {"/", "/register/"}:
        query.append("next=report")
    if error:
        query.append("google_error=1")
    return f"{path}?{'&'.join(query)}" if query else path


@bp.post("/api/auth/google/redirect")
def google_sign_in_redirect():
    flow = session.get("google_flow")
    if flow not in {"login", "register", "report"}:
        flow = "login"
    destination = session.get("google_destination")
    if destination not in {"evaluation", "report"}:
        destination = "evaluation"

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        payload = request.form
    csrf_cookie = request.cookies.get("g_csrf_token")
    csrf_body = payload.get("g_csrf_token")
    if (
        not isinstance(csrf_cookie, str)
        or not isinstance(csrf_body, str)
        or not compare_digest(csrf_cookie, csrf_body)
    ):
        return redirect(_google_redirect_location(flow, destination, error=True), code=303)

    try:
        result = _google_sign_in_result(payload.get("credential"))
    except ApiError:
        return redirect(_google_redirect_location(flow, destination, error=True), code=303)

    if result.get("status") == "profile_required":
        location = _google_redirect_location("register", destination)
    elif flow == "report" or destination == "report":
        location = "/report/"
    else:
        location = "/evaluation/"
    return redirect(location, code=303)


LOGIN_FAILURE_LIMIT = 5
LOGIN_LOCKOUT = timedelta(minutes=15)
INVALID_LOGIN = "Invalid email or password. After five failed attempts, wait 15 minutes before trying again."


@bp.post("/api/auth/login")
def login():
    payload = _json_body()
    email = payload.get("email")
    password = payload.get("password")
    if not isinstance(email, str) or not isinstance(password, str):
        raise ApiError("Email and password are required.")
    with connection("admin") as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            user = fetch_one(
                cursor,
                "SELECT id, password_hash, role, active, login_failed_attempts, login_attempt_expires_at "
                "FROM users WHERE email = %s FOR UPDATE",
                (email.strip().lower(),),
            )
            if not user or not user["active"] or not user["password_hash"]:
                raise ApiError(INVALID_LOGIN, 401)

            now = _utcnow_naive()
            expires_at = user["login_attempt_expires_at"]
            failures = user["login_failed_attempts"] if expires_at and expires_at > now else 0
            if failures >= LOGIN_FAILURE_LIMIT:
                raise ApiError(INVALID_LOGIN, 401)

            try:
                valid_password = _password_matches(user["password_hash"], password)
            except ValueError:
                valid_password = False
            if valid_password:
                if user["login_failed_attempts"]:
                    cursor.execute(
                        "UPDATE users SET login_failed_attempts = 0, login_attempt_expires_at = NULL WHERE id = %s",
                        (user["id"],),
                    )
                conn.commit()
            else:
                failures += 1
                if failures in {1, LOGIN_FAILURE_LIMIT}:
                    expires_at = now + LOGIN_LOCKOUT
                cursor.execute(
                    "UPDATE users SET login_failed_attempts = %s, login_attempt_expires_at = %s WHERE id = %s",
                    (failures, expires_at, user["id"]),
                )
                conn.commit()
                raise ApiError(INVALID_LOGIN, 401)
        finally:
            cursor.close()
    session.clear()
    session["user_id"] = user["id"]
    session.permanent = True
    return jsonify(role=user["role"])


@bp.get("/api/auth/me")
@require_role()
def me():
    user = request_user()
    return jsonify(
        id=user["id"],
        email=user["email"],
        role=user["role"],
    )


@bp.post("/api/auth/logout")
def logout():
    session.clear()
    return jsonify(status="ok")


@bp.get("/api/auth/registration-options")
def registration_options():
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        locations = fetch_all(
            cursor,
            "SELECT id, location_code AS code, name, is_central FROM campuses WHERE active = 1 ORDER BY name",
        )

        memberships = []
        office_sections = []
        units = []
        head_offices = []

        for target_type, table, has_campus, _ in OFFICE_SOURCES:
            category = "campus_office" if has_campus else "central_admin"
            if target_type == "office":
                rows = fetch_all(
                    cursor,
                    "SELECT office.code, office.title AS name FROM `offices` office "
                    "JOIN targets t ON t.office_id = office.id AND t.target_type = 'office' "
                    "WHERE t.active = 1 ORDER BY office.title",
                )
            elif has_campus:
                rows = fetch_all(
                    cursor,
                    f"SELECT office.code, office.title AS name, c.location_code AS campus_code "
                    f"FROM `{table}` office "
                    "JOIN campuses c ON c.id = office.campus_id AND c.active = 1 "
                    "ORDER BY office.id",
                )
            else:
                rows = fetch_all(
                    cursor,
                    f"SELECT code, title AS name FROM `{table}` ORDER BY id",
                )

            section_offices = []
            for row in rows:
                campus_code = row.get("campus_code")
                entry = {
                    "code": row["code"],
                    "name": row["name"],
                    "type": target_type,
                    "campus": None,
                    "category": category,
                }
                section_offices.append(
                    {
                        "id": row["code"],
                        "name": row["name"],
                        "unit_code": row["code"],
                        "target_type": target_type,
                        "campus_code": campus_code,
                        "student_leader_available": _student_leader_office_allowed(
                            target_type, row["code"], campus_code is not None
                        ),
                    }
                )
                if category == "campus_office":
                    units.append(entry)
                else:
                    head_offices.append(entry)

            if section_offices:
                memberships.extend(section_offices)
                office_sections.append({
                    "target_type": target_type,
                    "label": OFFICE_SECTION_LABELS[target_type],
                    "offices": section_offices,
                })

        cursor.close()

    memberships.sort(key=lambda m: m["name"].lower())
    units.sort(key=lambda u: u["name"].lower())
    head_offices.sort(key=lambda h: h["name"].lower())

    return jsonify(
        position_roles=POSITION_ROLES,
        locations=locations,
        service_years=SERVICE_YEARS,
        memberships=memberships,
        office_sections=office_sections,
        units=units,
        head_offices=head_offices,
        supervisors=[],
    )

CENTRAL_OFFICE_ROLES = {"director", "vice_president", "head_of_office"}
CAMPUS_BOUND_ROLES = set(POSITION_ROLE_CODES) - CENTRAL_OFFICE_ROLES


def _normalize_campus_name(value):
    if not isinstance(value, str):
        return ""
    normalized = re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()
    normalized = re.sub(r"^main\s+(?=\w)", "", normalized)
    normalized = re.sub(r"\s+(?:city|campus)$", "", normalized)
    return normalized


def _match_roster_campus(roster_campus, campuses):
    source = _normalize_campus_name(roster_campus)
    if not source:
        return None

    for campus in campuses:
        candidate_values = (
            campus.get("name"),
            campus.get("code"),
            campus.get("location_code"),
        )
        if any(_normalize_campus_name(candidate) == source for candidate in candidate_values):
            return campus

    best_campus = None
    best_score = 0
    for campus in campuses:
        for candidate in (
            campus.get("name"),
            campus.get("code"),
            campus.get("location_code"),
        ):
            normalized_candidate = _normalize_campus_name(candidate)
            if not normalized_candidate:
                continue
            score = fuzz.token_set_ratio(source, normalized_candidate)
            if score > best_score:
                best_score = score
                best_campus = campus

    return best_campus if best_score >= 85 else None


def _roster_campus(cursor, email):
    roster = fetch_one(
        cursor,
        "SELECT first_name, last_name, campus FROM users_counter "
        "WHERE LOWER(TRIM(email)) = %s AND status = 'Active' LIMIT 1",
        (email,),
    )
    if not roster:
        return None

    if "campus_id" in roster and "location_code" in roster:
        return roster

    campuses = fetch_all(
        cursor,
        "SELECT id, name, code, location_code FROM campuses "
        "WHERE active = 1",
    )
    campus = _match_roster_campus(roster.get("campus"), campuses)
    if campus:
        return {
            "first_name": roster.get("first_name"),
            "last_name": roster.get("last_name"),
            "campus_id": campus["id"],
            "location_code": campus["location_code"],
        }
    return {
        "first_name": roster.get("first_name"),
        "last_name": roster.get("last_name"),
        "campus_id": None,
        "location_code": None,
    }


@bp.get("/api/auth/registration-campus")
def registration_campus():
    identity = _pending_google_registration()
    if not identity:
        raise ApiError("Sign in with Google to verify your registration campus.", 401)
    email = identity["email"].strip().lower()
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            roster = _roster_campus(cursor, email)
        finally:
            cursor.close()
    allowed_roles = _registration_position_roles(email)
    if allowed_roles == ("student_leader",) and roster is not None and roster["campus_id"] is None:
        raise ApiError("Your roster record does not specify an active campus. Contact your administrator.", 409)
    return jsonify(
        location_code=roster["location_code"] if roster else None,
        roster_record_found=roster is not None,
        position_role=allowed_roles[0] if len(allowed_roles) == 1 else None,
        allowed_position_roles=allowed_roles,
    )


def _registration_position_roles(email):
    if STUDENT_CAPSU_EMAIL.fullmatch(email):
        return ("student_leader",)
    return POSITION_ROLE_CODES


def _roster_name_matches(roster, first_name, last_name):
    def normalize_name(value):
        return " ".join((value or "").casefold().split())

    return (
        normalize_name(roster["first_name"]) == normalize_name(first_name)
        and normalize_name(roster["last_name"]) == normalize_name(last_name)
    )


@bp.post("/api/auth/register")
def register():
    payload = _json_body()
    email = payload.get("email")
    password = payload.get("password")
    first_name = payload.get("first_name")
    last_name = payload.get("last_name")
    position_role = payload.get("position_role")
    office_unit_codes = payload.get("office_unit_codes", [])
    location_code = payload.get("location_code")
    years_of_service = payload.get("years_of_service")
    google_identity = None
    if payload.get("use_google") is True:
        google_identity = _pending_google_registration()
        if not google_identity:
            raise ApiError("Your Google verification expired. Sign in with Google again.", 401)
        email = google_identity["email"]
        password = token_urlsafe(48)

    normalized_email = email.strip().lower() if isinstance(email, str) else ""
    if not (CAPSU_EMAIL.fullmatch(normalized_email) or STUDENT_CAPSU_EMAIL.fullmatch(normalized_email)):
        return "", 204
    if not isinstance(password, str) or len(password) < 12:
        raise ApiError("Password must contain at least 12 characters.")
    if (
        not isinstance(first_name, str)
        or not isinstance(last_name, str)
        or not first_name.strip()
        or not last_name.strip()
        or len(first_name.strip()) > 100
        or len(last_name.strip()) > 100
    ):
        raise ApiError("First and last name must each contain 1 to 100 characters.")
    if not isinstance(position_role, str) or position_role not in POSITION_ROLE_CODES:
        raise ApiError("Select a valid position.")
    if position_role not in _registration_position_roles(normalized_email):
        raise ApiError("Your student email requires the Student Leader position.")
    if position_role == "student_leader":
        years_of_service = None
    elif not isinstance(years_of_service, str) or years_of_service not in SERVICE_YEAR_CODES:
        raise ApiError("Select valid years of service.")
    if (
        not isinstance(office_unit_codes, list)
        or any(not isinstance(code, str) for code in office_unit_codes)
    ):
        raise ApiError("Office/Unit selections must be a list of office codes.")
    if len(set(office_unit_codes)) != len(office_unit_codes):
        raise ApiError("An Office/Unit cannot be selected more than once.")
    if not isinstance(location_code, str):
        raise ApiError("Select a valid campus or office location.")

    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        stage = "validating assignments"
        try:
            conn.start_transaction()
            campus = fetch_one(
                cursor,
                "SELECT id, is_central FROM campuses WHERE location_code = %s AND active = 1",
                (location_code,),
            )
            if not campus:
                raise ApiError("Select a valid campus or office location.")
            roster = _roster_campus(cursor, normalized_email)
            if position_role in CAMPUS_BOUND_ROLES:
                if roster is None:
                    raise ApiError(
                        "Your email does not match an active campus roster record. Contact your administrator.",
                        409,
                    )
                if position_role in {"teaching_faculty", "student_leader"} and bool(campus["is_central"]):
                    raise ApiError("Select a campus outside Central Office.")
                if roster["campus_id"] is None:
                    raise ApiError("Your roster record does not specify an active campus. Contact your administrator.", 409)
                if not _roster_name_matches(roster, first_name, last_name):
                    raise ApiError("Your email and name must match your active campus roster record.")
                if campus["id"] != roster["campus_id"]:
                    raise ApiError("Select the campus listed in your official roster record.")
            if position_role == "director" and not bool(campus["is_central"]):
                raise ApiError("Directors must select Central Office.")
            if position_role == "vice_president" and not bool(campus["is_central"]):
                raise ApiError("Vice Presidents must select Central Office.")

            if position_role == "head_of_office" and not bool(campus["is_central"]):
                raise ApiError("Heads of Office must select Central Office.")

            offices_by_code = {}
            if office_unit_codes:
                placeholders = ", ".join(["%s"] * len(office_unit_codes))
                for target_type, table, has_campus, reference_column in OFFICE_SOURCES:
                    campus_join = (
                        "JOIN campuses c ON c.id = office.campus_id AND c.active = 1 "
                        if has_campus
                        else ""
                    )
                    campus_columns = (
                        "office.campus_id, c.is_central AS campus_is_central, "
                        if has_campus
                        else "NULL AS campus_id, NULL AS campus_is_central, "
                    )
                    rows = fetch_all(
                        cursor,
                        f"SELECT office.id AS source_id, office.code, {campus_columns}"
                        f"t.id AS target_id, t.active AS target_active "
                        f"FROM `{table}` office {campus_join}"
                        f"LEFT JOIN targets t ON t.{reference_column} = office.id "
                        "AND t.target_type = %s "
                        f"WHERE office.code IN ({placeholders})",
                        (target_type, *office_unit_codes),
                    )
                    for row in rows:
                        office = {
                            **row,
                            "target_type": target_type,
                            "reference_column": reference_column,
                        }
                        offices_by_code.setdefault(row["code"], []).append(office)

            if any(len(offices_by_code.get(code, [])) != 1 for code in office_unit_codes):
                raise ApiError("One of the selected Offices/Units is unavailable.", 409)
            for code in office_unit_codes:
                office = offices_by_code[code][0]
                campus_matches = office["campus_id"] == campus["id"]
                if position_role == "student_leader" and (
                    (office["campus_id"] is not None and not campus_matches)
                    or not _student_leader_office_allowed(office["target_type"], code, campus_matches)
                ):
                    raise ApiError("Select offices available to Student Leaders at your campus.")
            if any(
                offices_by_code[code][0]["target_id"] is not None
                and not offices_by_code[code][0]["target_active"]
                for code in office_unit_codes
            ):
                raise ApiError("One of the selected Offices/Units is inactive.", 409)

            stage = "creating account"
            cursor.execute(
                "INSERT INTO users "
                "(email, password_hash, first_name, last_name, role, campus_id, "
                "position_role, years_of_service, is_central_staff, active) "
                "VALUES (%s, %s, %s, %s, 'evaluator', %s, %s, %s, %s, 1)",
                (
                    normalized_email,
                    generate_password_hash(password),
                    first_name.strip(),
                    last_name.strip(),
                    campus["id"],
                    position_role,
                    years_of_service,
                    campus["is_central"],
                ),
            )
            user_id = cursor.lastrowid
            if google_identity:
                cursor.execute("UPDATE users SET google_sub = %s WHERE id = %s", (google_identity["sub"], user_id))
            stage = "preparing office targets"
            target_ids = []
            now = _utcnow_naive()
            for code in sorted(office_unit_codes):
                office = offices_by_code[code][0]
                target_id = office["target_id"]
                if target_id is None:
                    target_type = office["target_type"]
                    reference_column = office["reference_column"]
                    is_central = (
                        bool(office["campus_is_central"])
                        if office["campus_id"] is not None
                        else target_type in {"vice_president", "director"}
                    )
                    try:
                        cursor.execute(
                            f"INSERT INTO targets "
                            f"(target_type, {reference_column}, campus_id, is_central) "
                            "VALUES (%s, %s, %s, %s)",
                            (
                                target_type,
                                office["source_id"],
                                office["campus_id"],
                                is_central,
                            ),
                        )
                        target_id = cursor.lastrowid
                    except mysql.connector.IntegrityError as error:
                        if error.errno != 1062:
                            raise
                        target = fetch_one(
                            cursor,
                            f"SELECT id, active FROM targets "
                            f"WHERE target_type = %s AND {reference_column} = %s",
                            (target_type, office["source_id"]),
                        )
                        if not target:
                            raise
                        if not target["active"]:
                            raise ApiError("A selected Office/Unit was deactivated. Reload and try again.", 409) from None
                        target_id = target["id"]
                cursor.execute(
                    "INSERT IGNORE INTO cycle_targets (cycle_id, target_id) "
                    "SELECT c.id, %s FROM eval_cycles c "
                    "WHERE c.status = 'open' AND c.opens_at <= %s AND c.closes_at > %s "
                    "AND (c.target_type = 'all' OR c.target_type = %s)",
                    (target_id, now, now, office["target_type"]),
                )
                target_ids.append(target_id)

            stage = "saving memberships"
            if target_ids:
                cursor.executemany(
                    "INSERT INTO user_office_assignments (user_id, target_id, assignment_role) "
                    "VALUES (%s, %s, 'member')",
                    [(user_id, target_id) for target_id in target_ids],
                )
            stage = "committing registration"
            conn.commit()
        except mysql.connector.Error as error:
            conn.rollback()
            if error.errno == 1062 and stage == "creating account":
                raise ApiError("An account already exists for that email address.", 409) from None
            current_app.logger.error("Registration failed while %s (MySQL error %s).", stage, error.errno)
            if error.errno in {1205, 1213}:
                raise ApiError("Registration is temporarily busy. Please try again.", 503) from None
            raise ApiError("The server could not save your registration. Please contact support if this continues.", 500) from None
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
    if google_identity:
        _start_evaluator_session(user_id)
        return jsonify(status="registered", authenticated=True), 201
    return jsonify(status="registered"), 201
