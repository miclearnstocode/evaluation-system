import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime
from io import BytesIO
from unittest import TestCase
from unittest.mock import MagicMock, patch

from werkzeug.test import EnvironBuilder

from backend.app import create_app


class AnnouncementTests(TestCase):
    def setUp(self):
        self.client = create_app({"TESTING": True, "SECRET_KEY": "test"}).test_client()
        self.conn = MagicMock()
        self.cursor = self.conn.cursor.return_value
        self.cursor.lastrowid = 12

    @contextmanager
    def connection(self):
        yield self.conn

    def test_public_posts_and_files_are_filtered_by_publication(self):
        self.cursor.fetchall.side_effect = [
            [{"id": 1, "title": "News", "category": "news", "body": "Update", "published_at": datetime(2026, 12, 11)}],
            [{"id": 5, "announcement_id": 1, "kind": "qr", "filename": "code.png", "size": 12}],
        ]
        with patch("backend.routes.announcements.connection", self.connection):
            response = self.client.get("/api/announcements")
            self.assertEqual(response.get_json()["items"][0]["files"][0]["id"], 5)
            for call in self.cursor.execute.call_args_list:
                self.assertIn("a.published_at IS NOT NULL", call.args[0])
            self.cursor.fetchone.return_value = None
            self.assertEqual(self.client.get("/api/announcements/files/8").status_code, 404)
            self.assertIn("a.published_at IS NOT NULL", self.cursor.execute.call_args.args[0])

    def test_public_pdf_preview_is_inline_and_default_download_is_preserved(self):
        self.cursor.fetchone.return_value = {
            "filename": "guide.pdf", "media_type": "application/pdf",
            "kind": "attachment", "content": b"%PDF-1.7",
        }
        with patch("backend.routes.announcements.connection", self.connection):
            preview = self.client.get("/api/announcements/files/5?preview=1")
            download = self.client.get("/api/announcements/files/5")
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.mimetype, "application/pdf")
        self.assertTrue(preview.headers["Content-Disposition"].startswith("inline"))
        self.assertTrue(download.headers["Content-Disposition"].startswith("attachment"))

    def test_update_popup_returns_one_published_post_per_category(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.row_factory = sqlite3.Row
            db.create_function("OCTET_LENGTH", 1, len)
            db.executescript("""
                CREATE TABLE announcements (id INT, title TEXT, category TEXT, body TEXT,
                    published_at TEXT, announcement_date TEXT);
                INSERT INTO announcements VALUES
                    (1, 'Previous system', 'system_update', 'Text', '2026-12-10', NULL),
                    (2, 'Latest system', 'system_update', 'Text', '2026-12-12', NULL),
                    (3, 'Feature', 'feature_update', 'Text', '2026-12-09', NULL),
                    (4, 'News', 'news', 'Text', '2026-12-13', NULL),
                    (5, 'Draft feature', 'feature_update', 'Text', NULL, NULL);
                CREATE TABLE announcement_files (id INT, announcement_id INT, kind TEXT, filename TEXT, media_type TEXT, content BLOB);
                INSERT INTO announcement_files VALUES
                    (7, 2, 'attachment', 'guide.pdf', 'application/pdf', X'01'),
                    (8, 5, 'attachment', 'private.pdf', 'application/pdf', X'01');
            """)

            def fetch_updates(_cursor, query, params=()):
                if params:
                    return [dict(row) for row in db.execute(query.replace("%s", "?"), params)]
                return [
                    {**dict(row), "published_at": datetime.fromisoformat(row["published_at"])}
                    for row in db.execute(query)
                ]

            with patch("backend.routes.announcements.connection", self.connection), patch(
                "backend.routes.announcements.fetch_all", side_effect=fetch_updates
            ) as lookup:
                response = self.client.get("/api/announcements?updates=1")

        self.assertEqual(response.status_code, 200)
        self.assertEqual([post["id"] for post in response.get_json()["items"]], [4, 2, 3])
        self.assertEqual(response.get_json()["items"][1]["files"][0]["filename"], "guide.pdf")
        self.assertEqual(response.get_json()["items"][0]["files"], [])
        self.assertEqual(lookup.call_count, 2)
        self.assertEqual(lookup.call_args.args[2], (4, 2, 3))

    def test_admin_can_publish_with_qr_and_pdf(self):
        with patch("backend.core._current_user", return_value={"id": 4, "role": "admin"}), patch(
            "backend.routes.announcements.connection", self.connection
        ):
            response = self.client.post("/api/admin/announcements", data={
                "title": "Feature update", "category": "feature_update",
                "body": "The update is now available.", "status": "published",
                "announcement_date": "2026-12-10",
                "qr": (BytesIO(b"\x89PNG\r\n\x1a\n" + b"x" * 65536), "qr.png"),
                "attachments": (BytesIO(b"%PDF-1.7"), "guide.pdf"),
            })
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json(), {"id": 12})
        post = next(call.args[1] for call in self.cursor.execute.call_args_list if call.args[0].startswith("INSERT INTO announcements"))
        self.assertEqual(post[-1].isoformat(), "2026-12-10")
        files = [
            call.args[1][:4] for call in self.cursor.execute.call_args_list
            if call.args[0].startswith("INSERT INTO announcement_files")
        ]
        self.assertEqual(files, [
            (12, "attachment", "guide.pdf", "application/pdf"),
            (12, "qr", "qr.png", "image/png"),
        ])
        self.conn.commit.assert_called_once()

    def test_admin_accepts_indexed_attachments_forwarded_by_php_relay(self):
        with patch("backend.core._current_user", return_value={"id": 4, "role": "admin"}), patch(
            "backend.routes.announcements.connection", self.connection
        ):
            response = self.client.post("/api/admin/announcements", data={
                "title": "News", "category": "news", "body": "Two attachments.", "status": "published",
                "attachments[0]": (BytesIO(b"%PDF-1.7"), "one.pdf"),
                "attachments[1]": (BytesIO(b"%PDF-1.7"), "two.pdf"),
            })
        self.assertEqual(response.status_code, 201)
        filenames = [
            call.args[1][2] for call in self.cursor.execute.call_args_list
            if call.args[0].startswith("INSERT INTO announcement_files")
        ]
        self.assertEqual(filenames, ["one.pdf", "two.pdf"])

    def test_admin_can_publish_without_a_qr_image_or_attachments(self):
        with patch("backend.core._current_user", return_value={"id": 4, "role": "admin"}), patch(
            "backend.routes.announcements.connection", self.connection
        ):
            response = self.client.post("/api/admin/announcements", data={
                "title": "News", "category": "news", "body": "x", "status": "published",
                "qr": (BytesIO(), ""), "attachments": (BytesIO(), ""),
            })
        self.assertEqual(response.status_code, 201)
        self.conn.commit.assert_called_once()
        self.assertFalse(any("announcement_files" in call.args[0] for call in self.cursor.execute.call_args_list))

    def test_title_and_message_are_required(self):
        requests = (
            {"title": "", "body": "Message"},
            {"title": "Title", "body": " "},
        )
        for data in requests:
            with self.subTest(data=data), patch(
                "backend.core._current_user", return_value={"id": 4, "role": "admin"}
            ):
                response = self.client.post("/api/admin/announcements", data={
                    **data, "category": "news", "status": "draft",
                })
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.get_json()["error"], "Title and message are required.")

    def test_title_and_message_can_exceed_previous_character_limits(self):
        title = "T" * 181
        body = "M" * 10001
        with patch("backend.core._current_user", return_value={"id": 4, "role": "admin"}), patch(
            "backend.routes.announcements.connection", self.connection
        ):
            response = self.client.post("/api/admin/announcements", data={
                "title": title,
                "category": "news",
                "body": body,
                "status": "draft",
            })

        self.assertEqual(response.status_code, 201)
        insert = next(
            call for call in self.cursor.execute.call_args_list
            if call.args[0].startswith("INSERT INTO announcements")
        )
        self.assertEqual(insert.args[1][0], title)
        self.assertEqual(insert.args[1][2], body)

    def test_attachment_accepts_twenty_megabytes_and_rejects_larger_files(self):
        pdf = b"%PDF-1.7".ljust(20 * 1024 * 1024, b" ")
        with patch("backend.core._current_user", return_value={"id": 4, "role": "admin"}), patch(
            "backend.routes.announcements.connection", self.connection
        ):
            for content, status in ((pdf, 201), (pdf + b" ", 413)):
                with self.subTest(size=len(content)):
                    with closing(EnvironBuilder(path="/api/admin/announcements", method="POST", data={
                        "title": "News", "category": "news", "body": "See attached.", "status": "published",
                        "attachments": (BytesIO(content), "guide.pdf"),
                    })) as builder:
                        environ = builder.get_environ()
                        with environ["wsgi.input"]:
                            response = self.client.open(environ)
                    self.assertEqual(response.status_code, status)
        self.conn.commit.assert_called_once()

    def test_non_admin_cannot_manage_announcements_or_read_draft_files(self):
        with patch("backend.core._current_user", return_value={"id": 7, "role": "evaluator"}):
            self.assertEqual(self.client.get("/api/admin/announcements").status_code, 403)
            self.assertEqual(self.client.get("/api/admin/announcements/files/5").status_code, 403)
            self.assertEqual(self.client.post("/api/admin/announcements", data={}).status_code, 403)
