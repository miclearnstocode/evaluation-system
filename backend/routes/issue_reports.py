import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from datetime import date, datetime, time, timedelta, timezone
from html import escape
from io import BytesIO
from pathlib import Path
from textwrap import wrap
from threading import BoundedSemaphore

from mysql.connector import errorcode

from flask import Blueprint, current_app, jsonify, request, send_file

if __package__ and "." in __package__:
    from ..core import ApiError, _json_body, connection, fetch_all, request_user, require_role
    from ..issue_push import send_issue_push, validate_subscription
else:
    from core import ApiError, _json_body, connection, fetch_all, request_user, require_role
    from issue_push import send_issue_push, validate_subscription

bp = Blueprint("issue_reports_api", __name__)
FIELDS = "id, title, description, category, created_at"
IMAGE_LIMIT = 5 * 1024 * 1024
_PUSH_WORKERS = ThreadPoolExecutor(max_workers=2, thread_name_prefix="issue-push")
_PUSH_SLOTS = BoundedSemaphore(32)

ISSUE_STATUSES = {"open", "investigating", "resolved"}
DIAGNOSTIC_OPERATIONS = {
    "sign_in": "Evaluator sign-in",
    "google_sign_in": "Google sign-in",
    "target_list": "Evaluation target list",
    "survey_load": "Evaluation form",
    "submission": "Evaluation submission",
    "submission_confirmation": "Evaluation submission confirmation",
}
DIAGNOSTIC_FAILURES = {
    "connection": "The browser could not complete the request over the network.",
    "timeout": "The request exceeded its time limit.",
    "server": "The server returned an error while handling the request.",
    "offline": "The evaluator’s browser reported that it was offline.",
    "gateway_unavailable": "The gateway returned HTTP 502. It could not obtain a valid backend response.",
    "service_unavailable": "The service returned HTTP 503. The exact backend cause may appear in a separate report.",
    "gateway_timeout": "The gateway returned HTTP 504 before the backend completed the request.",
    "receipt_missing": "The backend did not confirm a saved submission after checking its receipt.",
    "confirmation_unauthorized": "The browser could not access the submission confirmation endpoint.",
    "confirmation_rejected": "The submission confirmation endpoint rejected the request.",
}

SERVER_CAUSES = {
    errorcode.ER_NO_SUCH_TABLE: ("database_schema", "A required database table is missing."),
    errorcode.ER_BAD_FIELD_ERROR: ("database_schema", "A required database column is missing."),
    errorcode.ER_BAD_NULL_ERROR: ("database_constraint", "A database column rejected a missing value."),
    errorcode.ER_NO_DEFAULT_FOR_FIELD: ("database_constraint", "A required database field was not supplied."),
    errorcode.ER_TABLEACCESS_DENIED_ERROR: ("database_permission", "The database account lacks access to a required table."),
    errorcode.ER_LOCK_DEADLOCK: ("database_lock", "A database transaction encountered a deadlock."),
    errorcode.ER_LOCK_WAIT_TIMEOUT: ("database_lock", "A database transaction timed out while waiting for a lock."),
    errorcode.CR_CONN_HOST_ERROR: ("database_connection", "The backend could not connect to its database."),
}



@contextmanager
def _report_db():
    path = Path(current_app.config["ISSUE_REPORT_DB"])
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.touch(mode=0o600, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=5)) as conn, conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS issue_reports ("
            "id INTEGER PRIMARY KEY, reporter_id INTEGER NOT NULL, reporter_email TEXT NOT NULL, "
            "title TEXT NOT NULL, description TEXT NOT NULL, category TEXT NOT NULL, "
            "created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')))"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_issue_reports_reporter ON issue_reports (reporter_id, id)"
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_issue_reports_created ON issue_reports (created_at)")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS issue_report_images ("
            "report_id INTEGER PRIMARY KEY REFERENCES issue_reports(id) ON DELETE CASCADE, "
            "media_type TEXT NOT NULL, content BLOB NOT NULL)"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS issue_report_triage ("
            "report_id INTEGER PRIMARY KEY REFERENCES issue_reports(id) ON DELETE CASCADE, "
            "status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'investigating', 'resolved')), "
            "diagnostic_code TEXT UNIQUE, occurrences INTEGER NOT NULL DEFAULT 1, last_seen TEXT)"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS issue_report_notification_state ("
            "admin_id INTEGER PRIMARY KEY, last_seen_report_id INTEGER NOT NULL)"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS issue_push_subscriptions ("
            "endpoint TEXT PRIMARY KEY, admin_id INTEGER NOT NULL, p256dh TEXT NOT NULL, auth TEXT NOT NULL)"
        )
        yield conn


def _read_image(upload):
    content = upload.stream.read(IMAGE_LIMIT + 1)
    if len(content) > IMAGE_LIMIT:
        raise ApiError("The image must be 5 MB or smaller.", 413)
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", content
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", content
    if content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        return "image/webp", content
    raise ApiError("Attach a PNG, JPEG, or WebP image.")


@bp.get("/api/issue-reports")
@require_role()
def own_reports():
    with _report_db() as conn:
        rows = conn.execute(
            f"SELECT {FIELDS} FROM issue_reports WHERE reporter_id = ? ORDER BY id DESC",
            (request_user()["id"],),
        ).fetchall()
    return jsonify(items=[dict(row) for row in rows])


@bp.post("/api/issue-reports")
@require_role()
def submit_report():
    multipart = request.mimetype == "multipart/form-data"
    if multipart:
        request.max_content_length = IMAGE_LIMIT + 64 * 1024
    payload = request.form if multipart else _json_body()
    title = payload.get("title")
    description = payload.get("description")
    category = payload.get("category")
    if not isinstance(category, str) or category not in {"error", "bug", "concern", "recommendation"}:
        raise ApiError("Select a report type.")
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 120:
        raise ApiError("Enter a title up to 120 characters.")
    if not isinstance(description, str) or not 1 <= len(description.strip()) <= 4000:
        raise ApiError("Describe the issue in up to 4,000 characters.")
    uploads = [upload for upload in request.files.getlist("image") if upload.filename] if multipart else []
    if len(uploads) > 1:
        raise ApiError("Attach one image per report.")
    image = _read_image(uploads[0]) if uploads else None
    user = request_user()
    with _report_db() as conn:
        cursor = conn.execute(
            "INSERT INTO issue_reports (reporter_id, reporter_email, title, description, category) VALUES (?, ?, ?, ?, ?)",
            (user["id"], user["email"], title.strip(), description.strip(), category),
        )
        report_id = cursor.lastrowid
        if image:
            conn.execute(
                "INSERT INTO issue_report_images (report_id, media_type, content) VALUES (?, ?, ?)",
                (report_id, *image),
            )
    if user["role"] == "evaluator":
        _queue_issue_push()
    return jsonify(id=report_id), 201


def _diagnostic_snapshot(title, description):
    lines = "".join(
        f'<text x="32" y="{132 + position * 24}" font-size="17">{escape(line)}</text>'
        for position, line in enumerate(wrap(description, width=68))
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="720" height="220" viewBox="0 0 720 220">'
        '<rect width="720" height="220" rx="20" fill="#f8fafc"/>'
        '<g font-family="sans-serif" fill="#0c356a">'
        '<text x="32" y="46" font-size="16">CAPSU diagnostic snapshot</text>'
        f'<text x="32" y="88" font-size="26" font-weight="bold">{escape(title)}</text>'
        f'{lines}</g></svg>'
    ).encode("utf-8")


def _save_diagnostic(operation, failure, description):
    title = DIAGNOSTIC_OPERATIONS[operation]
    code = f"{operation}:{failure}"
    with _report_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        updated = conn.execute(
            "UPDATE issue_report_triage SET occurrences = occurrences + 1, "
            "last_seen = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE diagnostic_code = ?",
            (code,),
        )
        if not updated.rowcount:
            report = conn.execute(
                "INSERT INTO issue_reports (reporter_id, reporter_email, title, description, category) "
                "VALUES (0, '', ?, ?, 'error')",
                (title, description),
            )
            conn.execute(
                "INSERT INTO issue_report_images (report_id, media_type, content) VALUES (?, ?, ?)",
                (report.lastrowid, "image/svg+xml", _diagnostic_snapshot(title, description)),
            )
            conn.execute(
                "INSERT INTO issue_report_triage (report_id, diagnostic_code, last_seen) "
                "VALUES (?, ?, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))",
                (report.lastrowid, code),
            )
    if not updated.rowcount:
        _queue_issue_push()



def record_unexpected_diagnostic(path, method, error):
    operation = {
        ("POST", "/api/auth/login"): "sign_in",
        ("POST", "/api/auth/google"): "google_sign_in",
        ("GET", "/api/auth/google/config"): "google_sign_in",
        ("GET", "/api/evaluator/targets"): "target_list",
        ("POST", "/api/evaluator/submit"): "submission",
        ("POST", "/api/evaluator/submission-receipt"): "submission_confirmation",
    }.get((method, path))
    if method == "GET" and path.startswith("/api/evaluator/targets/") and path.endswith("/form"):
        operation = "survey_load"
    if operation is None:
        return
    failure, description = SERVER_CAUSES.get(
        getattr(error, "errno", None), ("backend_error", "The backend encountered an unexpected error.")
    )
    with_reason = f"{failure}_{getattr(error, 'errno')}" if failure != "backend_error" else failure
    try:
        _save_diagnostic(operation, with_reason, description)
    except (OSError, sqlite3.Error):
        current_app.logger.warning("Automatic issue report could not be stored.")


@bp.post("/api/issue-reports/diagnostics")
def submit_diagnostic():
    # Sign-in errors can occur before a session exists. Accept only bounded, anonymous codes.
    request.max_content_length = 1024
    payload = _json_body()
    operation = payload.get("operation")
    failure = payload.get("failure")
    if (
        set(payload) != {"operation", "failure"}
        or not isinstance(operation, str) or operation not in DIAGNOSTIC_OPERATIONS
        or not isinstance(failure, str) or failure not in DIAGNOSTIC_FAILURES
    ):
        raise ApiError("Invalid diagnostic code.")
    _save_diagnostic(operation, failure, DIAGNOSTIC_FAILURES[failure])
    return "", 204


@bp.patch("/api/admin/issue-reports/<int:report_id>/status")
@require_role("admin")
def update_report_status(report_id):
    status = _json_body().get("status")
    if not isinstance(status, str) or status not in ISSUE_STATUSES:
        raise ApiError("Select a valid issue status.")
    with _report_db() as conn:
        updated = conn.execute(
            "INSERT INTO issue_report_triage (report_id, status) "
            "SELECT id, ? FROM issue_reports WHERE id = ? "
            "ON CONFLICT(report_id) DO UPDATE SET status = excluded.status",
            (status, report_id),
        )
        if not updated.rowcount:
            raise ApiError("Issue report not found.", 404)
    return jsonify(status=status)


def _report_date_boundary(value: str, days: int = 0) -> str:
    day = date.fromisoformat(value)
    if day.isoformat() != value:
        raise ValueError
    manila = timezone(timedelta(hours=8))
    local = datetime.combine(day + timedelta(days=days), time.min, tzinfo=manila)
    return local.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _push_is_configured(config):
    return all(config.get(key) for key in ("WEB_PUSH_PUBLIC_KEY", "WEB_PUSH_PRIVATE_KEY", "WEB_PUSH_SUBJECT"))


def _queue_issue_push():
    app = current_app._get_current_object()
    if not _push_is_configured(app.config) or not _PUSH_SLOTS.acquire(blocking=False):
        return
    try:
        _PUSH_WORKERS.submit(_deliver_issue_push, app)
    except RuntimeError:
        _PUSH_SLOTS.release()


def _deliver_issue_push(app):
    try:
        with app.app_context():
            with _report_db() as db:
                subscriptions = db.execute("SELECT * FROM issue_push_subscriptions").fetchall()
            if not subscriptions:
                return
            with connection() as conn, closing(conn.cursor(dictionary=True)) as cursor:
                active = {
                    row["id"] for row in fetch_all(cursor, "SELECT id FROM users WHERE role = 'admin' AND active = 1")
                }
            for row in subscriptions:
                if row["admin_id"] not in active:
                    continue
                subscription = {"endpoint": row["endpoint"], "keys": {"p256dh": row["p256dh"], "auth": row["auth"]}}
                try:
                    status = send_issue_push(subscription, app.config["WEB_PUSH_PRIVATE_KEY"], app.config["WEB_PUSH_SUBJECT"])
                    if status in {404, 410}:
                        with _report_db() as db:
                            db.execute(
                                "DELETE FROM issue_push_subscriptions WHERE endpoint = ? AND auth = ? AND p256dh = ?",
                                (row["endpoint"], row["auth"], row["p256dh"]),
                            )
                    elif not 200 <= status < 300:
                        app.logger.warning("Issue push delivery rejected (HTTP %s).", status)
                except Exception:
                    app.logger.warning("Issue push delivery failed.")
    except Exception:
        app.logger.warning("Could not prepare issue push delivery.")
    finally:
        _PUSH_SLOTS.release()


@bp.get("/api/admin/issue-reports/push")
@require_role("admin")
def issue_push_config():
    config = current_app.config
    return jsonify(public_key=config["WEB_PUSH_PUBLIC_KEY"] if _push_is_configured(config) else None)


@bp.post("/api/admin/issue-reports/push")
@require_role("admin")
def subscribe_issue_push():
    if not _push_is_configured(current_app.config):
        raise ApiError("Background alerts are not configured.", 503)
    request.max_content_length = 4096
    try:
        subscription = validate_subscription(_json_body())
    except ValueError as error:
        raise ApiError(str(error)) from None
    with _report_db() as db:
        db.execute(
            "INSERT INTO issue_push_subscriptions (endpoint, admin_id, p256dh, auth) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(endpoint) DO UPDATE SET admin_id = excluded.admin_id, "
            "p256dh = excluded.p256dh, auth = excluded.auth",
            (subscription["endpoint"], request_user()["id"],
             subscription["keys"]["p256dh"], subscription["keys"]["auth"]),
        )
    return "", 204


@bp.delete("/api/admin/issue-reports/push")
@require_role("admin")
def unsubscribe_issue_push():
    endpoint = _json_body().get("endpoint")
    if not isinstance(endpoint, str) or not 1 <= len(endpoint) <= 2048:
        raise ApiError("Enter a valid browser subscription.")
    with _report_db() as db:
        db.execute("DELETE FROM issue_push_subscriptions WHERE endpoint = ? AND admin_id = ?", (endpoint, request_user()["id"]))
    return "", 204


@bp.get("/api/admin/issue-reports/notifications")
@require_role("admin")
def issue_notifications():
    admin_id = request_user()["id"]
    with _report_db() as conn:
        summary = conn.execute(
            "SELECT COUNT(*) AS unread, COALESCE(MAX(id), 0) AS latest_id FROM issue_reports "
            "WHERE id > COALESCE((SELECT last_seen_report_id FROM issue_report_notification_state "
            "WHERE admin_id = ?), 0)",
            (admin_id,),
        ).fetchone()
    return jsonify(dict(summary))


@bp.post("/api/admin/issue-reports/notifications/read")
@require_role("admin")
def read_issue_notifications():
    report_id = _json_body().get("through_id")
    if type(report_id) is not int or not 0 < report_id <= 9223372036854775807:
        raise ApiError("Enter a valid report ID.")
    with _report_db() as conn:
        updated = conn.execute(
            "INSERT INTO issue_report_notification_state (admin_id, last_seen_report_id) "
            "SELECT ?, id FROM issue_reports WHERE id = ? "
            "ON CONFLICT(admin_id) DO UPDATE SET last_seen_report_id = "
            "MAX(last_seen_report_id, excluded.last_seen_report_id)",
            (request_user()["id"], report_id),
        )
        if not updated.rowcount:
            raise ApiError("Issue report not found.", 404)
    return "", 204


@bp.get("/api/admin/issue-reports")
@require_role("admin")
def admin_reports():
    try:
        page = int(request.args.get("page", "1"))
        per_page = int(request.args.get("per_page", "5"))
    except ValueError:
        raise ApiError("Enter a valid page and page size.") from None
    if page < 1 or per_page not in {5, 10, 25}:
        raise ApiError("Choose a positive page and a page size of 5, 10, or 25.")

    from_date = request.args.get("from", "")
    to_date = request.args.get("to", "")
    conditions = []
    params = []
    try:
        if from_date:
            conditions.append("created_at >= ?")
            params.append(_report_date_boundary(from_date))
        if to_date:
            conditions.append("created_at < ?")
            params.append(_report_date_boundary(to_date, days=1))
    except (ValueError, OverflowError):
        raise ApiError("Enter valid dates for the report filter.") from None
    if from_date and to_date and from_date > to_date:
        raise ApiError("Choose an end date on or after the start date.")

    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    with _report_db() as conn:
        conn.execute("BEGIN")
        total = conn.execute(f"SELECT COUNT(*) FROM issue_reports{where}", params).fetchone()[0]
        page_count = max(1, (total + per_page - 1) // per_page)
        page = min(page, page_count)
        rows = conn.execute(
            f"SELECT {FIELDS}, reporter_email, EXISTS (SELECT 1 FROM issue_report_images "
            "WHERE report_id = issue_reports.id) AS has_image, "
            "COALESCE(triage.status, 'open') AS status, triage.diagnostic_code, "
            "triage.occurrences, triage.last_seen FROM issue_reports "
            f"LEFT JOIN issue_report_triage triage ON triage.report_id = issue_reports.id{where} "
            "ORDER BY id DESC LIMIT ? OFFSET ?",
            (*params, per_page, (page - 1) * per_page),
        ).fetchall()
    return jsonify(items=[dict(row) for row in rows], total=total, page=page, page_count=page_count)


@bp.get("/api/admin/issue-reports/<int:report_id>/image")
@require_role("admin")
def report_image(report_id):
    with _report_db() as conn:
        image = conn.execute(
            "SELECT media_type, content FROM issue_report_images WHERE report_id = ?",
            (report_id,),
        ).fetchone()
    if not image:
        raise ApiError("Image not found.", 404)
    response = send_file(BytesIO(image["content"]), mimetype=image["media_type"])
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response
