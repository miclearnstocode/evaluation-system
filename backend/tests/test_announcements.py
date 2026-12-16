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
