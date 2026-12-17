from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from backend.app import create_app
from backend.routes.issue_reports import _report_db, record_unexpected_diagnostic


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


    def test_anonymous_diagnostics_are_grouped_and_only_admin_can_update_status(self):
        with TemporaryDirectory() as directory:
            app = create_app({
                "TESTING": True, "SECRET_KEY": "test",
                "ISSUE_REPORT_DB": str(Path(directory) / "issue-reports.sqlite3"),
            })
            client = app.test_client()
            endpoint = "/api/issue-reports/diagnostics"
            event = {"operation": "submission", "failure": "timeout"}
            self.assertEqual(client.post(endpoint, json={**event, "answers": "private"}).status_code, 400)
            self.assertEqual(client.post(endpoint, json={**event, "failure": "arbitrary error"}).status_code, 400)
            self.assertEqual(client.post(endpoint, json=event).status_code, 204)
            self.assertEqual(client.post(endpoint, json=event).status_code, 204)

            with patch("backend.core._current_user", return_value={"id": 1, "role": "admin"}):
                result = client.get("/api/admin/issue-reports").get_json()
                self.assertEqual(result["total"], 1)
                issue = result["items"][0]
                self.assertEqual(issue["reporter_email"], "")
                self.assertEqual(issue["diagnostic_code"], "submission:timeout")
                self.assertEqual(issue["occurrences"], 2)
                self.assertEqual(issue["status"], "open")
                self.assertNotIn("private", issue["description"])
                status_url = f"/api/admin/issue-reports/{issue['id']}/status"
                self.assertEqual(client.patch(status_url, json={"status": "unknown"}).status_code, 400)
                self.assertEqual(client.patch("/api/admin/issue-reports/999/status", json={"status": "resolved"}).status_code, 404)
                for status in ("investigating", "resolved", "open"):
                    self.assertEqual(client.patch(status_url, json={"status": status}).get_json(), {"status": status})
                    self.assertEqual(client.get("/api/admin/issue-reports").get_json()["items"][0]["status"], status)

            with patch("backend.core._current_user", return_value={"id": 7, "role": "evaluator"}):
                self.assertEqual(client.patch(status_url, json={"status": "resolved"}).status_code, 403)
                self.assertEqual(client.get("/api/issue-reports").get_json()["items"], [])

    def test_submission_confirmation_diagnostics_are_accepted(self):
        with TemporaryDirectory() as directory:
            app = create_app({
                "TESTING": True, "SECRET_KEY": "test",
                "ISSUE_REPORT_DB": str(Path(directory) / "issue-reports.sqlite3"),
            })
            client = app.test_client()
            response = client.post("/api/issue-reports/diagnostics", json={
                "operation": "submission_confirmation",
                "failure": "receipt_missing",
            })
            self.assertEqual(response.status_code, 204)

            with patch("backend.core._current_user", return_value={"id": 1, "role": "admin"}):
                issue = client.get("/api/admin/issue-reports").get_json()["items"][0]
            self.assertEqual(issue["diagnostic_code"], "submission_confirmation:receipt_missing")
            self.assertIn("receipt", issue["description"].lower())


    def test_backend_cause_and_snapshot_exclude_raw_error_text(self):
        from mysql.connector import ProgrammingError, errorcode

        with TemporaryDirectory() as directory:
            app = create_app({
                "TESTING": True, "SECRET_KEY": "test",
                "ISSUE_REPORT_DB": str(Path(directory) / "issue-reports.sqlite3"),
            })
            with app.app_context():
                missing_table = ProgrammingError(msg="private diagnostic detail", errno=errorcode.ER_NO_SUCH_TABLE)
                record_unexpected_diagnostic("/api/evaluator/submit", "POST", missing_table)
                record_unexpected_diagnostic("/api/evaluator/submission-receipt", "POST", missing_table)
            with patch("backend.core._current_user", return_value={"id": 1, "role": "admin"}):
                client = app.test_client()
                issues = client.get("/api/admin/issue-reports").get_json()["items"]
                issue = next(item for item in issues if item["diagnostic_code"].startswith("submission:"))
                confirmation_issue = next(
                    item for item in issues if item["diagnostic_code"].startswith("submission_confirmation:")
                )
                self.assertEqual(issue["description"], "A required database table is missing.")
                self.assertEqual(
                    confirmation_issue["diagnostic_code"],
                    "submission_confirmation:database_schema_1146",
                )
                self.assertEqual(issue["has_image"], 1)
                image = client.get(f"/api/admin/issue-reports/{issue['id']}/image")
                self.assertEqual(image.mimetype, "image/svg+xml")
                self.assertIn(b"A required database table is missing.", image.data)
                self.assertNotIn(b"private diagnostic detail", image.data)


    def test_notification_read_state_follows_each_admin_account(self):
        with TemporaryDirectory() as directory:
            app = create_app({
                "TESTING": True, "SECRET_KEY": "test",
                "ISSUE_REPORT_DB": str(Path(directory) / "issue-reports.sqlite3"),
            })
            first_device = app.test_client()
            second_device = app.test_client()
            with app.app_context(), _report_db() as conn:
                conn.executemany(
                    "INSERT INTO issue_reports (reporter_id, reporter_email, title, description, category) "
                    "VALUES (7, '', ?, 'Details', 'bug')",
                    [("First issue",), ("Second issue",)],
                )
            endpoint = "/api/admin/issue-reports/notifications"
            with patch("backend.core._current_user") as identity:
                identity.return_value = {"id": 7, "role": "evaluator"}
                self.assertEqual(first_device.get(endpoint).status_code, 403)
                self.assertEqual(first_device.post(endpoint + "/read", json={"through_id": 2}).status_code, 403)
                identity.return_value = {"id": 1, "role": "admin"}
                self.assertEqual(first_device.get(endpoint).get_json(), {"unread": 2, "latest_id": 2})
                self.assertEqual(first_device.post(endpoint + "/read", json={"through_id": 2}).status_code, 204)
                self.assertEqual(first_device.post(endpoint + "/read", json={"through_id": 1}).status_code, 204)
                self.assertEqual(second_device.get(endpoint).get_json(), {"unread": 0, "latest_id": 0})
                identity.return_value = {"id": 2, "role": "admin"}
                self.assertEqual(second_device.get(endpoint).get_json(), {"unread": 2, "latest_id": 2})


    def test_push_subscription_is_admin_only_and_new_issues_queue_delivery(self):
        import base64
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec

        def encoded(value):
            return base64.urlsafe_b64encode(value).decode().rstrip("=")

        key = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint,
        )
        payload = {
            "endpoint": "https://fcm.googleapis.com/fcm/send/example",
            "keys": {"p256dh": encoded(key), "auth": encoded(bytes(16))},
        }
        with TemporaryDirectory() as directory:
            app = create_app({
                "TESTING": True, "SECRET_KEY": "test",
                "ISSUE_REPORT_DB": str(Path(directory) / "issue-reports.sqlite3"),
                "WEB_PUSH_PUBLIC_KEY": encoded(key), "WEB_PUSH_PRIVATE_KEY": "test-private",
                "WEB_PUSH_SUBJECT": "mailto:ops@example.test",
            })
            client = app.test_client()
            endpoint = "/api/admin/issue-reports/push"
            with patch("backend.core._current_user") as identity, patch(
                "backend.routes.issue_reports._queue_issue_push"
            ) as queue:
                identity.return_value = {"id": 7, "role": "evaluator", "email": "evaluator@example.test"}
                self.assertEqual(client.post(endpoint, json=payload).status_code, 403)
                issue = {"title": "Problem", "category": "bug", "description": "The page would not load."}
                self.assertEqual(client.post("/api/issue-reports", json=issue).status_code, 201)
                event = {"operation": "survey_load", "failure": "timeout"}
                self.assertEqual(client.post("/api/issue-reports/diagnostics", json=event).status_code, 204)
                self.assertEqual(client.post("/api/issue-reports/diagnostics", json=event).status_code, 204)
                self.assertEqual(queue.call_count, 2)

                identity.return_value = {"id": 1, "role": "admin"}
                self.assertEqual(client.get(endpoint).get_json(), {"public_key": encoded(key)})
                self.assertEqual(client.post(endpoint, json={**payload, "endpoint": "https://localhost/push"}).status_code, 400)
                self.assertEqual(client.post(endpoint, json=payload).status_code, 204)
                with app.app_context(), _report_db() as db:
                    self.assertEqual(db.execute("SELECT admin_id FROM issue_push_subscriptions").fetchone()[0], 1)
                self.assertEqual(client.delete(endpoint, json={"endpoint": payload["endpoint"]}).status_code, 204)
                with app.app_context(), _report_db() as db:
                    self.assertIsNone(db.execute("SELECT admin_id FROM issue_push_subscriptions").fetchone())
