from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from backend.app import create_app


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
