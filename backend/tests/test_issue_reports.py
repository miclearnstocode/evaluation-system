from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from backend.app import create_app
from backend.routes.issue_reports import _report_db


class IssueReportTests(TestCase):
    def test_report_storage_and_access_are_separate_from_mysql(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "issue-reports.sqlite3"
            mysql = Mock(side_effect=AssertionError("Report storage must use SQLite"))
            app = create_app({
                "TESTING": True, "SECRET_KEY": "test", "ISSUE_REPORT_DB": str(path), "DB_FACTORY": mysql,
            })
            client = app.test_client()
            payload = {"title": "Blank screen", "category": "bug", "description": "The page showed a blank screen."}
            with patch("backend.core._current_user") as identity:
                identity.return_value = None
                self.assertEqual(client.post("/api/issue-reports", json=payload).status_code, 401)
                self.assertFalse(path.exists())

                identity.return_value = {"id": 7, "role": "evaluator", "email": "first@example.test"}
                created = client.post("/api/issue-reports", json={**payload, "reporter_id": 8})
                self.assertEqual(created.status_code, 201)
                self.assertTrue(path.exists())
                own = client.get("/api/issue-reports").get_json()["items"]
                self.assertEqual(own[0]["id"], created.get_json()["id"])
                self.assertEqual(own[0]["description"], payload["description"])
                self.assertNotIn("reporter_email", own[0])
                self.assertEqual(client.get("/api/admin/issue-reports").status_code, 403)
                for category in ("concern", "recommendation"):
                    response = client.post("/api/issue-reports", json={**payload, "category": category})
                    self.assertEqual(response.status_code, 201)
                image = b"\x89PNG\r\n\x1a\n" + b"image bytes"
                attached = client.post("/api/issue-reports", data={
                    **payload, "image": (BytesIO(image), "screenshot.png"),
                })
                self.assertEqual(attached.status_code, 201)
                image_url = f"/api/admin/issue-reports/{attached.get_json()['id']}/image"
                self.assertEqual(client.get(image_url).status_code, 403)

                identity.return_value = {"id": 8, "role": "evaluator", "email": "second@example.test"}
                self.assertEqual(client.get("/api/issue-reports").get_json()["items"], [])

                identity.return_value = {"id": 1, "role": "admin", "email": "admin@example.test"}
                inbox = client.get("/api/admin/issue-reports")
                self.assertEqual(inbox.get_json()["items"][0]["reporter_email"], "first@example.test")
                self.assertEqual(inbox.get_json()["items"][0]["has_image"], 1)
                response = client.get(image_url)
                self.assertEqual(response.data, image)
                self.assertEqual(response.mimetype, "image/png")
            mysql.assert_not_called()


    def test_admin_inbox_filters_by_manila_day_and_returns_one_page(self):
        with TemporaryDirectory() as directory:
            app = create_app({
                "TESTING": True, "SECRET_KEY": "test",
                "ISSUE_REPORT_DB": str(Path(directory) / "issue-reports.sqlite3"),
            })
            dates = ["2026-12-15T15:59:59Z"] + ["2026-12-15T16:00:00Z"] * 6 + ["2026-12-16T16:00:00Z"]
            with app.app_context(), _report_db() as conn:
                conn.executemany(
                    "INSERT INTO issue_reports (reporter_id, reporter_email, title, description, category, created_at) "
                    "VALUES (7, 'first@example.test', 'Report', 'Details', 'bug', ?)",
                    [(timestamp,) for timestamp in dates],
                )
            with patch("backend.core._current_user", return_value={"id": 1, "role": "admin"}):
                client = app.test_client()
                url = "/api/admin/issue-reports?from=2026-12-16&to=2026-12-16&per_page=5"
                first = client.get(url).get_json()
                self.assertEqual((first["total"], first["page_count"], first["page"]), (6, 2, 1))
                self.assertEqual([row["id"] for row in first["items"]], [7, 6, 5, 4, 3])
                second = client.get(url + "&page=2").get_json()
                self.assertEqual([row["id"] for row in second["items"]], [2])
                self.assertEqual(client.get(url + "&page=50").get_json()["page"], 2)
                self.assertEqual(client.get("/api/admin/issue-reports?per_page=26").status_code, 400)
                self.assertEqual(client.get("/api/admin/issue-reports?from=2026-12-17&to=2026-12-16").status_code, 400)
