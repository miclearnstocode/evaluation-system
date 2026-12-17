from datetime import date, timedelta
from io import BytesIO

from flask import Blueprint, send_file
from werkzeug.utils import secure_filename

if __package__ and "." in __package__:
    from ..core import ApiError, _audit, _utcnow_naive, connection, fetch_all, fetch_one, jsonify, request, request_user, require_role
else:
    from core import ApiError, _audit, _utcnow_naive, connection, fetch_all, fetch_one, jsonify, request, request_user, require_role

bp = Blueprint("announcement_api", __name__)
CATEGORIES = {"news", "system_update", "feature_update"}
QR_LIMIT = 2 * 1024 * 1024
ATTACHMENT_LIMIT = 20 * 1024 * 1024
MAX_ATTACHMENTS = 4


def _list_announcements(public, updates_only=False):
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            where = "WHERE a.published_at IS NOT NULL" if public else ""
            sort = "COALESCE(a.announcement_date, DATE(a.published_at + INTERVAL 8 HOUR))" if public else "a.updated_at"
            columns = "id, title, category, body, published_at, announcement_date"
            if updates_only:
                posts = fetch_all(
                    cursor,
                    f"SELECT {columns} FROM ("
                    f"SELECT {columns}, ROW_NUMBER() OVER (PARTITION BY category "
                    "ORDER BY published_at DESC, id DESC) AS category_rank "
                    "FROM announcements WHERE published_at IS NOT NULL "
                    "AND category IN ('news', 'system_update', 'feature_update')"
                    ") AS ranked WHERE category_rank = 1 ORDER BY published_at DESC, id DESC",
                )
                post_ids = tuple(post["id"] for post in posts)
                placeholders = ", ".join(["%s"] * len(post_ids))
                files = fetch_all(
                    cursor, "SELECT id, announcement_id, kind, filename, media_type, OCTET_LENGTH(content) AS size "
                    f"FROM announcement_files WHERE announcement_id IN ({placeholders}) ORDER BY id",
                    post_ids,
                ) if post_ids else []
            else:
                posts = fetch_all(
                    cursor, "SELECT a.id, a.title, a.category, a.body, a.published_at, a.announcement_date FROM announcements a "
                    f"{where} ORDER BY {sort} DESC, a.id DESC"
                )
                files = fetch_all(
                    cursor, "SELECT f.id, f.announcement_id, f.kind, f.filename, f.media_type, OCTET_LENGTH(f.content) AS size "
                    "FROM announcement_files f JOIN announcements a ON a.id = f.announcement_id "
                    f"{where} ORDER BY f.id"
                )
        finally:
            cursor.close()
    by_id = {post["id"]: post for post in posts}
    for post in posts:
        published_at = post["published_at"]
        display_date = post.get("announcement_date") or ((published_at + timedelta(hours=8)).date() if published_at else None)
        post["announcement_date"] = display_date.isoformat() if display_date else None
        post["published_at"] = published_at.isoformat() + "Z" if published_at else None
        post["files"] = []
    for file in files:
        post = by_id.get(file.pop("announcement_id"))
        if post:
            post["files"].append(file)
    return jsonify(items=posts)


@bp.get("/api/announcements")
def public_announcements():
    return _list_announcements(public=True, updates_only=request.args.get("updates") == "1")


@bp.get("/api/admin/announcements")
@require_role("admin")
def admin_announcements():
    return _list_announcements(public=False)


def _file_response(file_id, public):
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            visibility = "AND a.published_at IS NOT NULL" if public else ""
            file = fetch_one(
                cursor, "SELECT f.filename, f.media_type, f.kind, f.content "
                "FROM announcement_files f JOIN announcements a ON a.id = f.announcement_id "
                f"WHERE f.id = %s {visibility}",
                (file_id,),
            )
        finally:
            cursor.close()
    if not file:
        raise ApiError("File not found.", 404)
    previewable = file["media_type"] in {"image/png", "image/jpeg", "image/webp", "application/pdf"}
    inline_preview = request.args.get("preview") == "1" and previewable
    response = send_file(
        BytesIO(file["content"]), mimetype=file["media_type"],
        download_name=file["filename"], as_attachment=file["kind"] != "qr" and not inline_preview,
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@bp.get("/api/announcements/files/<int:file_id>")
def public_file(file_id):
    return _file_response(file_id, public=True)


@bp.get("/api/admin/announcements/files/<int:file_id>")
@require_role("admin")
def admin_file(file_id):
    return _file_response(file_id, public=False)


def _read_upload(upload, kind):
    limit = QR_LIMIT if kind == "qr" else ATTACHMENT_LIMIT
    content = upload.stream.read(limit + 1)
    if len(content) > limit:
        message = "The QR image must be 2 MB or smaller." if kind == "qr" else "Each attachment must be 20 MB or smaller."
        raise ApiError(message, 413)
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        suffix, media_type = "png", "image/png"
    elif content.startswith(b"\xff\xd8\xff"):
        suffix, media_type = "jpg", "image/jpeg"
    elif content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        suffix, media_type = "webp", "image/webp"
    elif kind == "attachment" and content.startswith(b"%PDF-"):
        suffix, media_type = "pdf", "application/pdf"
    else:
        raise ApiError("Upload a PNG, JPEG, or WebP image, or a PDF attachment.")
    filename = secure_filename(upload.filename or "").rsplit(".", 1)[0][:165] or kind
    return kind, f"{filename}.{suffix}", media_type, content


@bp.post("/api/admin/announcements")
@bp.patch("/api/admin/announcements/<int:announcement_id>")
@require_role("admin")
def save_announcement(announcement_id=None):
    request.max_content_length = MAX_ATTACHMENTS * ATTACHMENT_LIMIT + QR_LIMIT + 1024 * 1024
    title = request.form.get("title", "").strip()
    body = request.form.get("body", "").strip()
    category = request.form.get("category")
    status = request.form.get("status")
    raw_date = request.form.get("announcement_date", "").strip()
    try:
        announcement_date = date.fromisoformat(raw_date) if raw_date else None
        if announcement_date and (announcement_date.isoformat() != raw_date or announcement_date.year < 1000):
            raise ValueError
    except ValueError:
        raise ApiError("Enter a valid announcement date.") from None
    if not title or not body:
        raise ApiError("Title and message are required.")
    if category not in CATEGORIES or status not in {"draft", "published"}:
        raise ApiError("Select a valid category and publication status.")
    uploads = [
        file for key, file in request.files.items(multi=True)
        if file.filename and (key in {"attachments", "attachments[]"}
                              or (key.startswith("attachments[") and key.endswith("]") and key[12:-1].isdigit()))
    ]
    if len(uploads) > MAX_ATTACHMENTS:
        raise ApiError("An announcement can have up to four attachments.")
    files = [_read_upload(file, "attachment") for file in uploads]
    qr = request.files.get("qr")
    if qr and qr.filename:
        files.append(_read_upload(qr, "qr"))
    try:
        removed = {int(value) for value in request.form.getlist("remove_file")}
    except ValueError:
        raise ApiError("Invalid file selection.") from None

    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            now = _utcnow_naive()
            if announcement_id is None:
                cursor.execute(
                    "INSERT INTO announcements (title, category, body, published_at, announcement_date) VALUES (%s, %s, %s, %s, %s)",
                    (title, category, body, now if status == "published" else None, announcement_date or (now + timedelta(hours=8)).date()),
                )
                announcement_id = cursor.lastrowid
                action = "create"
            else:
                post = fetch_one(cursor, "SELECT published_at FROM announcements WHERE id = %s FOR UPDATE", (announcement_id,))
                if not post:
                    raise ApiError("Announcement not found.", 404)
                existing = fetch_all(cursor, "SELECT id, kind FROM announcement_files WHERE announcement_id = %s", (announcement_id,))
                removed.update(file["id"] for file in existing if file["kind"] == "qr" and qr)
                attached = sum(file["kind"] == "attachment" and file["id"] not in removed for file in existing)
                if attached + len(uploads) > MAX_ATTACHMENTS:
                    raise ApiError("Remove an existing attachment before adding more than four.")
                for file_id in removed:
                    cursor.execute("DELETE FROM announcement_files WHERE id = %s AND announcement_id = %s", (file_id, announcement_id))
                cursor.execute(
                    "UPDATE announcements SET title = %s, category = %s, body = %s, published_at = %s, "
                    "announcement_date = COALESCE(%s, announcement_date), "
                    "updated_at = CURRENT_TIMESTAMP WHERE id = %s",
                    (title, category, body, (post["published_at"] or now) if status == "published" else None, announcement_date, announcement_id),
                )
                action = "update"
            for file in files:
                cursor.execute(
                    "INSERT INTO announcement_files (announcement_id, kind, filename, media_type, content) "
                    "VALUES (%s, %s, %s, %s, %s)", (announcement_id, *file),
                )
            _audit(cursor, request_user(), action, "announcement", announcement_id)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
    return jsonify(id=announcement_id), 201 if action == "create" else 200


@bp.delete("/api/admin/announcements/<int:announcement_id>")
@require_role("admin")
def delete_announcement(announcement_id):
    with connection() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("DELETE FROM announcements WHERE id = %s", (announcement_id,))
            if not cursor.rowcount:
                raise ApiError("Announcement not found.", 404)
            _audit(cursor, request_user(), "delete", "announcement", announcement_id)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
    return jsonify(status="deleted")
