import sqlite3
from contextlib import closing, contextmanager
from datetime import date, datetime, time, timedelta, timezone
from io import BytesIO
from pathlib import Path

from flask import Blueprint, current_app, jsonify, request, send_file

if __package__ and "." in __package__:
    from ..core import ApiError, _json_body, request_user, require_role
else:
    from core import ApiError, _json_body, request_user, require_role

bp = Blueprint("issue_reports_api", __name__)
FIELDS = "id, title, description, category, created_at"
IMAGE_LIMIT = 5 * 1024 * 1024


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
    return jsonify(id=report_id), 201


def _report_date_boundary(value: str, days: int = 0) -> str:
    day = date.fromisoformat(value)
    if day.isoformat() != value:
        raise ValueError
    manila = timezone(timedelta(hours=8))
    local = datetime.combine(day + timedelta(days=days), time.min, tzinfo=manila)
    return local.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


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
            f"WHERE report_id = issue_reports.id) AS has_image FROM issue_reports{where} "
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
