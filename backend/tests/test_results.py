import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import patch

from mysql.connector import IntegrityError

from backend.app import create_app
from backend.core import _load_survey


class ResultsCursor:
    def __init__(self):
        self.executed = []

    def execute(self, query, parameters=None):
        self.executed.append((query, parameters))

    def close(self):
        pass


class ResultsConnection:
    def __init__(self):
        self.db_cursor = ResultsCursor()

    def cursor(self, dictionary=False):
        return self.db_cursor

    def commit(self):
        pass

    def start_transaction(self):
        pass

    def rollback(self):
        pass


class AdminResultsTests(unittest.TestCase):
    def test_evaluator_response_access_changes_are_audited(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch(
            "backend.core._current_user", return_value={"id": 1, "role": "admin"}
        ), patch("backend.routes.admin.connection", fake_connection), patch(
            "backend.routes.admin.fetch_one",
            return_value={"id": 7, "role": "evaluator", "active": 1},
        ):
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            response = client.patch("/api/admin/users/7", json={"active": False})

        self.assertEqual(response.status_code, 200)
        audit_entry = next(
            parameters
            for query, parameters in connection.db_cursor.executed
            if "INSERT INTO admin_audit_log" in query
        )
        self.assertEqual(audit_entry[:4], (1, "disable", "evaluator_response_access", "7"))

    def test_audit_log_hides_record_ids_and_returns_evaluator_name(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        rows = [{
            "id": 12,
            "admin_email": "admin@capsu.edu.ph",
            "action": "disable",
            "event_type": "score",
            "evaluator_name": "Ada Evaluator",
            "evaluator_context": "Cycle One / Office Alpha",
            "created_at": datetime(2026, 12, 7, 9, 0),
        }]

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch(
            "backend.core._current_user", return_value={"id": 1, "role": "admin"}
        ), patch("backend.routes.admin.connection", fake_connection), patch(
            "backend.routes.admin.fetch_all", return_value=rows
        ) as fetch_all:
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            response = client.get("/api/admin/audit-log")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["items"][0]["evaluator_name"], "Ada Evaluator")
        self.assertEqual(response.get_json()["items"][0]["evaluator_context"], "Cycle One / Office Alpha")
        self.assertNotIn("entity_id", response.get_json()["items"][0])
        query = fetch_all.call_args.args[1]
        self.assertIn("LEFT JOIN users subject", query)
        select_list = query.split("FROM admin_audit_log", 1)[0]
        self.assertNotIn("l.entity_id", select_list)

    def test_cycle_survey_loader_reads_active_sections_and_questions(self):
        cursor = ResultsCursor()
        survey = {
            "id": 4,
            "title": "Current title",
            "description": "Current description",
            "status": "published",
        }
        sections = [{"id": 8, "title": "Service", "sort_order": 0}]
        questions = [{
            "id": 9,
            "type": "scale",
            "question_text": "Current question",
            "required": 0,
            "sort_order": 0,
            "scale_min": 1,
            "scale_max": 5,
            "min_label": None,
            "max_label": None,
            "score_weight": 2,
        }]
        options = []

        with patch("backend.core.fetch_one", return_value=survey), patch(
            "backend.core.fetch_all", side_effect=[sections, questions, options]
        ) as fetch_all:
            loaded = _load_survey(cursor, 4, include_scoring=True)

        self.assertEqual(loaded["title"], "Current title")
        self.assertEqual(loaded["description"], "Current description")
        self.assertEqual(loaded["sections"][0]["questions"][0]["question_text"], "Current question")
        self.assertIs(loaded["sections"][0]["questions"][0]["required"], False)
        self.assertIn("FROM sections", fetch_all.call_args_list[0].args[1])
        self.assertIn("FROM questions", fetch_all.call_args_list[1].args[1])
        self.assertTrue(
            all(
                "cycle_survey_snapshots" not in call.args[1]
                and "cycle_survey_questions" not in call.args[1]
                for call in fetch_all.call_args_list
            )
        )

    def test_standing_is_restricted_to_admin_and_super_admin_accounts(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})

        with patch("backend.core._current_user", return_value={"id": 4, "role": "evaluator"}):
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 4
            response = client.get("/api/admin/standing")

        self.assertEqual(response.status_code, 403)

    def test_admin_can_create_a_restricted_admin_account(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        connection.db_cursor.lastrowid = 15

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch(
            "backend.core._current_user", return_value={"id": 1, "role": "admin"}
        ), patch("backend.routes.admin.connection", fake_connection):
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            response = client.post(
                "/api/admin/users",
                json={
                    "first_name": "Office",
                    "last_name": "Admin",
                    "email": "office.admin@capsu.edu.ph",
                    "password": "secure-admin-password",
                    "role": "admin",
                },
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json(), {"id": 15})
        query, parameters = connection.db_cursor.executed[0]
        self.assertIn("VALUES (%s, %s, %s, %s, 'admin', 1)", query)
        self.assertEqual(
            parameters[:3],
            ("Office", "Admin", "office.admin@capsu.edu.ph"),
        )
        self.assertTrue(parameters[3])

    def test_super_admin_can_update_a_draft_survey(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        sections = [{"title": "Service", "questions": [{"text": "Was it helpful?"}]}]

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch(
            "backend.core._current_user", return_value={"id": 2, "role": "super_admin"}
        ), patch("backend.routes.admin.connection", fake_connection), patch(
            "backend.routes.admin.fetch_one", return_value={"id": 5, "status": "draft"}
        ), patch("backend.routes.admin.validate_survey_payload", return_value=sections), patch(
            "backend.routes.admin._update_survey_content"
        ) as update_content:
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 2
            response = client.put(
                "/api/admin/surveys/5",
                json={"title": "Updated survey", "description": "Revised", "sections": sections},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"status": "updated"})
        self.assertTrue(any("UPDATE surveys SET title" in query for query, _ in connection.db_cursor.executed))
        self.assertTrue(all("DELETE FROM sections" not in query for query, _ in connection.db_cursor.executed))
        update_content.assert_called_once_with(connection.db_cursor, 5, sections)

    def test_published_survey_updates_in_place_and_preserves_old_questions(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        sections = [{"title": "Service", "questions": [{"text": "Was it helpful?"}]}]

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch(
            "backend.core._current_user", return_value={"id": 2, "role": "super_admin"}
        ), patch("backend.routes.admin.connection", fake_connection), patch(
            "backend.routes.admin.fetch_one",
            return_value={"id": 5, "status": "published"},
        ), patch("backend.routes.admin.validate_survey_payload", return_value=sections), patch(
            "backend.routes.admin._update_survey_content"
        ) as update_content:
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 2
            response = client.put(
                "/api/admin/surveys/5",
                json={"title": "Updated survey", "sections": sections},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"status": "updated"})
        self.assertTrue(any("UPDATE surveys SET title" in query for query, _ in connection.db_cursor.executed))
        self.assertTrue(all("DELETE FROM sections" not in query for query, _ in connection.db_cursor.executed))
        update_content.assert_called_once_with(connection.db_cursor, 5, sections)

    def test_super_admin_can_delete_unreferenced_survey(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch(
            "backend.core._current_user", return_value={"id": 2, "role": "super_admin"}
        ), patch("backend.routes.admin.connection", fake_connection), patch(
            "backend.routes.admin.fetch_one", side_effect=[{"id": 5}, None]
        ), patch.object(connection, "start_transaction") as start_transaction:
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 2
            response = client.delete("/api/admin/surveys/5")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"status": "deleted"})
        self.assertTrue(any("DELETE FROM surveys" in query for query, _ in connection.db_cursor.executed))
        self.assertTrue(any("INSERT INTO admin_audit_log" in query for query, _ in connection.db_cursor.executed))
        start_transaction.assert_not_called()

    def test_super_admin_cannot_delete_survey_used_by_cycle(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch(
            "backend.core._current_user", return_value={"id": 2, "role": "super_admin"}
        ), patch("backend.routes.admin.connection", fake_connection), patch(
            "backend.routes.admin.fetch_one", side_effect=[{"id": 5}, {"id": 9}]
        ):
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 2
            response = client.delete("/api/admin/surveys/5")

        self.assertEqual(response.status_code, 409)
        self.assertIn("evaluation cycle", response.get_json()["error"])
        self.assertFalse(any("DELETE FROM surveys" in query for query, _ in connection.db_cursor.executed))

    def test_survey_delete_reports_foreign_key_conflict_instead_of_server_error(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch(
            "backend.core._current_user", return_value={"id": 2, "role": "super_admin"}
        ), patch("backend.routes.admin.connection", fake_connection), patch(
            "backend.routes.admin.fetch_one", side_effect=[{"id": 5}, None]
        ), patch.object(
            connection.db_cursor,
            "execute",
            side_effect=IntegrityError(msg="foreign key conflict", errno=1451),
        ), patch.object(connection, "rollback") as rollback:
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 2
            response = client.delete("/api/admin/surveys/5")

        self.assertEqual(response.status_code, 409)
        self.assertIn("referenced by an evaluation cycle", response.get_json()["error"])
        rollback.assert_called_once()

    def test_survey_builder_routes_reject_regular_admins_and_evaluators(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        client = app.test_client()
        actions = [
            ("POST", "/api/admin/surveys"),
            ("GET", "/api/admin/surveys/5"),
            ("PUT", "/api/admin/surveys/5"),
            ("DELETE", "/api/admin/surveys/5"),
            ("POST", "/api/admin/surveys/5/publish"),
            ("POST", "/api/admin/surveys/5/clone"),
        ]
        with client.session_transaction() as session:
            session["user_id"] = 2
        for role in ("admin", "evaluator"):
            with patch("backend.core._current_user", return_value={"id": 2, "role": role}):
                for method, url in actions:
                    with self.subTest(role=role, method=method, url=url):
                        self.assertEqual(client.open(url, method=method).status_code, 403)

    def test_super_admin_creates_survey_and_admin_can_list_it(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        sections = [{"title": "Service", "questions": [{"text": "Was it helpful?"}]}]
        connection.db_cursor.lastrowid = 15
        surveys = [{"id": 15, "title": "Office form", "status": "draft"}]

        @contextmanager
        def fake_connection(*args):
            yield connection

        client = app.test_client()
        with client.session_transaction() as session:
            session["user_id"] = 2
        with patch("backend.routes.admin.connection", fake_connection), patch(
            "backend.routes.admin.validate_survey_payload", return_value=sections
        ), patch("backend.routes.admin._insert_survey_content") as insert_content, patch(
            "backend.routes.admin.fetch_all", return_value=surveys
        ):
            with patch("backend.core._current_user", return_value={"id": 2, "role": "super_admin"}):
                response = client.post("/api/admin/surveys", json={"title": "Office form", "sections": sections})
                self.assertEqual(response.status_code, 201)
                self.assertEqual(response.get_json(), {"id": surveys[0]["id"]})
                insert_content.assert_called_once_with(connection.db_cursor, surveys[0]["id"], sections)
                self.assertEqual(client.get("/api/admin/surveys").get_json(), {"items": surveys})
            with patch("backend.core._current_user", return_value={"id": 2, "role": "admin"}):
                self.assertEqual(client.get("/api/admin/surveys").get_json(), {"items": surveys})
            with patch("backend.core._current_user", return_value={"id": 2, "role": "evaluator"}):
                self.assertEqual(client.get("/api/admin/surveys").status_code, 403)


    def test_admin_standing_contains_only_the_office_mean(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        cycle = {
            "id": 3,
            "name": "Current cycle",
            "survey_id": 4,
            "status": "closed",
        }
        targets = [
            {
                "target_id": 9,
                "target_name": "Office Alpha",
                "target_type": "director",
                "campus_id": None,
                "campus_name": None,
                "is_central": 1,
            }
        ]
        score_rows = [
            {
                "target_id": 9,
                "mean_score": "4.00",
                "section_scores": b'[{"section_id":1,"title":"Service","score":8.0}]',
                "response_enabled": 1,
                "evaluator_email": "first@capsu.edu.ph",
            },
            {
                "target_id": 9,
                "mean_score": "2.00",
                "section_scores": b'[{"section_id":1,"title":"Service","score":4.0}]',
                "response_enabled": 0,
                "evaluator_email": "second@capsu.edu.ph",
            },
        ]

        @contextmanager
        def fake_connection(*args):
            yield connection

        def fake_fetch_all(cursor, query, parameters=()):
            if "FROM eval_cycles" in query:
                return [cycle]
            if "FROM evaluator_response_scores" in query:
                self.assertIn("p.response_enabled = 1", query)
                return [row for row in score_rows if row["response_enabled"]]
            if "FROM cycle_targets" in query:
                return targets
            raise AssertionError(f"Unexpected query: {query}")

        with patch("backend.core._current_user", return_value={"id": 2, "role": "admin"}), patch(
            "backend.routes.admin.connection", fake_connection
        ), patch("backend.routes.admin.fetch_all", side_effect=fake_fetch_all) as fetch_all, patch(
            "backend.routes.admin._audit"
        ):
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 2
            response = client.get("/api/admin/standing?cycle_id=3")

        self.assertEqual(response.status_code, 200)
        item = response.get_json()["items"][0]
        self.assertEqual(item["office_mean_score"], 4.0)
        self.assertNotIn("response_count", item)
        self.assertNotIn("section_means", item)
        self.assertNotIn("evaluator_means", item)
        score_query = next(call.args[1] for call in fetch_all.call_args_list if "FROM evaluator_response_scores" in call.args[1])
        self.assertNotIn("evaluator_email", score_query)
        self.assertNotIn("JOIN users", score_query)

    def test_super_admin_standing_includes_section_and_evaluator_means(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        cycle = {
            "id": 3,
            "name": "Current cycle",
            "survey_id": 4,
            "status": "closed",
        }
        targets = [
            {
                "target_id": 9,
                "target_name": "Office Alpha",
                "target_type": "director",
                "campus_id": None,
                "campus_name": None,
                "is_central": 1,
            }
        ]
        score_rows = [
            {
                "target_id": 9,
                "mean_score": "4.00",
                "section_scores": '[{"section_id":1,"title":"Service","score":8.0}]',
                "response_enabled": 1,
            },
            {
                "target_id": 9,
                "mean_score": "2.00",
                "section_scores": '[{"section_id":1,"title":"Service","score":4.0}]',
                "response_enabled": 0,
            },
        ]

        @contextmanager
        def fake_connection(*args):
            yield connection

        def fake_fetch_all(cursor, query, parameters=()):
            if "FROM eval_cycles" in query:
                return [cycle]
            if "FROM sections" in query:
                return [{"id": 1, "title": "Service"}]
            if "FROM evaluator_response_scores" in query:
                self.assertNotIn("email", query)
                self.assertIn("p.response_enabled = 1", query)
                return [row for row in score_rows if row["response_enabled"]]
            if "FROM cycle_targets" in query:
                return targets
            raise AssertionError(f"Unexpected query: {query}")

        with patch(
            "backend.core._current_user", return_value={"id": 1, "role": "super_admin"}
        ), patch("backend.routes.admin.connection", fake_connection), patch(
            "backend.routes.admin.fetch_all", side_effect=fake_fetch_all
        ), patch("backend.routes.admin._audit"):
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            response = client.get("/api/admin/standing?cycle_id=3")

        self.assertEqual(response.status_code, 200)
        item = response.get_json()["items"][0]
        self.assertEqual(item["office_mean_score"], 4.0)
        self.assertEqual(item["response_count"], 1)
        self.assertEqual(item["section_means"], [
            {"section_id": 1, "title": "Service", "mean_score": 8.0},
        ])
        self.assertEqual(item["evaluator_means"], [
            {"evaluator_number": 1, "mean_score": 4.0},
        ])

    def test_super_admin_result_options_include_only_active_cycle_targets(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        cycle = {"id": 3, "name": "Closed cycle", "status": "closed"}
        target = {
            "id": 9,
            "name": "Office Alpha",
            "target_type": "director",
            "campus_id": None,
            "is_central": 1,
            "campus_name": None,
            "office_head_name": "Dr. Alex Rivera",
        }

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch(
            "backend.core._current_user", return_value={"id": 1, "role": "super_admin"}
        ), patch("backend.routes.admin.connection", fake_connection), patch(
            "backend.routes.admin.fetch_all",
            side_effect=[[cycle], [{"target_id": 9}], [target]],
        ) as fetch_all:
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            response = client.get("/api/admin/results/options")

        self.assertEqual(response.status_code, 200)
        self.assertIn("t.office_head_name", fetch_all.call_args.args[1])
        self.assertEqual(response.get_json(), {"cycles": [{**cycle, "target_ids": [9]}], "targets": [target]})

    def test_admin_submissions_includes_evaluator_names_without_individual_scores(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        rows = [
            {
                "submitted": 1,
                "mean_score": Decimal("22.43"),
                "response_enabled": 1,
                "evaluator_id": 7,
                "evaluator_name": "Private Evaluator",
                "section_scores": [{"section_id": 11, "score": 18.0}],
            },
            {
                "submitted": 0,
                "mean_score": None,
                "response_enabled": None,
                "evaluator_id": 8,
                "evaluator_name": "Another Evaluator",
                "section_scores": None,
            },
            {
                "submitted": 1,
                "mean_score": Decimal("40.00"),
                "response_enabled": 0,
                "evaluator_id": 9,
                "evaluator_name": "Excluded Evaluator",
                "section_scores": [{"section_id": 11, "score": 40.0}],
            },
        ]
        sections = [{"id": 11, "title": "Service"}]

        @contextmanager
        def fake_connection(*args):
            yield connection

        def fake_fetch_all(cursor, query, parameters=()):
            return sections if "FROM sections" in query else rows

        with patch("backend.core._current_user", return_value={"id": 1, "role": "admin"}), patch(
            "backend.routes.admin.connection", fake_connection
        ), patch(
            "backend.routes.admin.fetch_one",
            return_value={"id": 3, "status": "open", "survey_id": 4},
        ), patch(
            "backend.routes.admin._load_cycle_target", return_value={"target_name": "Office Alpha"}
        ), patch("backend.routes.admin.fetch_all", side_effect=fake_fetch_all) as fetch_all:
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            response = client.get("/api/admin/submissions?cycle_id=3&target_id=9")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {
            "items": [
                {"evaluator_id": 7, "evaluator_name": "Private Evaluator", "submitted": True, "response_enabled": True},
                {"evaluator_id": 8, "evaluator_name": "Another Evaluator", "submitted": False, "response_enabled": False},
                {"evaluator_id": 9, "evaluator_name": "Excluded Evaluator", "submitted": True, "response_enabled": False},
            ],
            "office_mean": 22.43,
            "section_means": [
                {"section_id": 11, "title": "Service", "mean_score": 18.0},
            ],
        })
        query = fetch_all.call_args_list[1].args[1]
        selected_columns = query.split("FROM users", 1)[0]
        self.assertIn("CONCAT_WS(' ', u.first_name, u.last_name)", selected_columns)
        for private_field in ("email", "submitted_at", "user_id", "submission_token", "total_score"):
            self.assertNotIn(private_field, selected_columns)
        self.assertIn("ORDER BY p.id IS NULL, u.last_name, u.first_name", query)

    def test_admin_can_toggle_submitted_response_in_score_means(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch(
            "backend.core._current_user", return_value={"id": 1, "role": "admin"}
        ), patch("backend.routes.admin.connection", fake_connection), patch(
            "backend.routes.admin.fetch_one",
            side_effect=[
                {"id": 3, "status": "closed"},
                {"id": 20, "response_enabled": 1},
            ],
        ), patch(
            "backend.routes.admin._load_cycle_target",
            return_value={"target_name": "Office Alpha"},
        ):
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            response = client.patch(
                "/api/admin/submissions/response-status",
                json={"cycle_id": 3, "target_id": 9, "evaluator_id": 7, "enabled": False},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"enabled": False})
        self.assertTrue(any(
            "UPDATE participation SET response_enabled" in query
            for query, _ in connection.db_cursor.executed
        ))
        audit_entry = next(
            parameters
            for query, parameters in connection.db_cursor.executed
            if "INSERT INTO admin_audit_log" in query
        )
        self.assertEqual(audit_entry[:4], (1, "disable", "evaluator_response", "7:3:9"))

    def test_super_admin_submission_list_excludes_disabled_scores_from_means(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        cycle = {"id": 3, "status": "closed", "survey_id": 4}
        items = [
            {
                "submitted": 1,
                "response_enabled": 1,
                "total_score": Decimal("155.00"),
                "mean_score": Decimal("22.14"),
                "section_scores": [
                    {"section_id": 11, "title": "Service", "score": 18.0},
                    {"section_id": 12, "title": "Support", "score": 24.0},
                ],
            },
            {
                "submitted": 0,
                "response_enabled": None,
                "total_score": None,
                "mean_score": None,
                "section_scores": None,
            },
            {
                "submitted": 1,
                "response_enabled": 0,
                "total_score": Decimal("300.00"),
                "mean_score": Decimal("40.00"),
                "section_scores": [
                    {"section_id": 11, "title": "Service", "score": 40.0},
                    {"section_id": 12, "title": "Support", "score": 40.0},
                ],
            },
        ]
        sections = [
            {"id": 11, "title": "Service"},
            {"id": 12, "title": "Support"},
            {"id": 13, "title": "Facilities"},
        ]

        @contextmanager
        def fake_connection(*args):
            yield connection

        def fake_fetch_all(cursor, query, parameters=()):
            if "FROM sections" in query:
                return sections
            return items

        with patch(
            "backend.core._current_user", return_value={"id": 1, "role": "super_admin"}
        ), patch("backend.routes.admin.connection", fake_connection), patch(
            "backend.routes.admin.fetch_one",
            side_effect=[cycle, {"target_name": "Office Alpha"}],
        ), patch(
            "backend.routes.admin._load_cycle_target",
            return_value={"target_name": "Office Alpha"},
        ), patch("backend.routes.admin.fetch_all", side_effect=fake_fetch_all), patch(
            "backend.routes.admin._audit"
        ):
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            response = client.get(
                "/api/admin/super-admin/submissions?cycle_id=3&target_id=9"
            )

        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["items"][0]["total_score"], 155.0)
        self.assertEqual(body["items"][0]["mean_score"], 22.14)
        self.assertEqual(body["items"][2]["total_score"], None)
        self.assertEqual(body["items"][2]["mean_score"], None)
        self.assertEqual([item["evaluator_number"] for item in body["items"]], [1, 2, 3])
        self.assertEqual([item["response_enabled"] for item in body["items"]], [True, False, False])
        self.assertEqual(
            set(body["items"][0]),
            {"evaluator_number", "submitted", "response_enabled", "total_score", "mean_score"},
        )
        self.assertEqual(body["office_mean"], 22.14)
        self.assertEqual(body["section_means"], [
            {"section_id": 11, "title": "Service", "mean_score": 18.0},
            {"section_id": 12, "title": "Support", "mean_score": 24.0},
            {"section_id": 13, "title": "Facilities", "mean_score": None},
        ])

    def test_super_admin_can_view_anonymous_comments_for_an_office(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        token = "123e4567-e89b-12d3-a456-426614174000"
        cycle = {
            "status": "closed",
            "opens_at": datetime(2026, 1, 1),
            "closes_at": datetime(2026, 2, 1),
        }
        comments = [
            {
                "id": 44,
                "question_id": 12,
                "question": "Additional comments",
                "body": "Please contact me at evaluator@capsu.edu.ph",
                "status": "pending",
            }
        ]

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch(
            "backend.core._current_user", return_value={"id": 1, "role": "super_admin"}
        ), patch("backend.routes.admin.connection", fake_connection), patch(
            "backend.routes.admin.fetch_one",
            return_value=cycle,
        ), patch(
            "backend.routes.admin._load_cycle_target",
            return_value={"target_name": "Office Alpha"},
        ), patch(
            "backend.routes.admin.fetch_all", return_value=comments
        ), patch("backend.routes.admin._audit"):
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            response = client.get("/api/admin/super-admin/comments?cycle_id=3&target_id=9")
            old_response = client.get(f"/api/admin/super-admin/submissions/{token}/comments")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json()["items"][0]["body"],
            "Please contact me at [email redacted]",
        )
        self.assertEqual(set(response.get_json()["items"][0]), {"question", "body"})
        self.assertIn(old_response.status_code, {404, 405})

    def test_super_admin_office_comments_route_requires_super_admin(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        with patch(
            "backend.core._current_user", return_value={"id": 1, "role": "admin"}
        ):
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            response = client.get(
                "/api/admin/super-admin/comments?cycle_id=3&target_id=9"
            )

        self.assertEqual(response.status_code, 403)

    def test_cycle_mutations_require_super_admin(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        client = app.test_client()
        with client.session_transaction() as session:
            session["user_id"] = 1
        actions = [
            ("POST", "/api/admin/cycles"),
            ("PUT", "/api/admin/cycles/3/rules"),
            ("PATCH", "/api/admin/cycles/3/schedule"),
            ("POST", "/api/admin/cycles/3/open"),
            ("POST", "/api/admin/cycles/3/close"),
        ]
        with patch("backend.core._current_user", return_value={"id": 1, "role": "admin"}):
            for method, url in actions:
                with self.subTest(method=method, url=url):
                    self.assertEqual(client.open(url, method=method, json={}).status_code, 403)

    def test_super_admin_can_create_and_list_draft_cycles(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        connection.db_cursor.lastrowid = 3
        cycle = {"id": 3, "name": "Upcoming cycle", "status": "draft"}
        client = app.test_client()

        @contextmanager
        def fake_connection(*args):
            yield connection

        with client.session_transaction() as session:
            session["user_id"] = 1
        with patch("backend.core._current_user", return_value={"id": 1, "role": "super_admin"}), patch(
            "backend.routes.admin.connection", fake_connection
        ), patch("backend.routes.admin.fetch_one", return_value={"id": 5, "status": "published"}), patch(
            "backend.routes.admin._insert_all_cycle_targets"
        ) as insert_targets, patch("backend.routes.admin._insert_default_rules"), patch(
            "backend.routes.admin.fetch_all", side_effect=[[cycle], [{"target_id": 9}]]
        ) as fetch_all:
            created = client.post("/api/admin/cycles", json={
                "name": cycle["name"],
                "survey_id": 5,
                "opens_at": "2026-12-01T00:00:00Z",
                "closes_at": "2026-12-31T00:00:00Z",
            })
            listed = client.get("/api/admin/cycles")

        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.get_json(), {"id": 3})
        insert_targets.assert_called_once_with(connection.db_cursor, 3)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.get_json(), {"items": [{**cycle, "target_ids": [9]}]})
        self.assertNotIn("c.status IN", fetch_all.call_args_list[0].args[1])

    def test_super_admin_can_save_cycle_schedule_in_utc(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        cycle = {"status": "draft", "opens_at": datetime(2026, 12, 1), "closes_at": datetime(2026, 12, 5)}

        @contextmanager
        def fake_connection(*args):
            yield connection

        client = app.test_client()
        with client.session_transaction() as session:
            session["user_id"] = 1
        with patch("backend.core._current_user", return_value={"id": 1, "role": "super_admin"}), patch(
            "backend.routes.admin.connection", fake_connection
        ), patch("backend.routes.admin.fetch_one", return_value=cycle):
            response = client.patch("/api/admin/cycles/3/schedule", json={
                "opens_at": "2026-12-02T08:00:00+08:00",
                "closes_at": "2026-12-06T18:30:00+08:00",
            })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {
            "opens_at": "2026-12-02T00:00:00+00:00",
            "closes_at": "2026-12-06T10:30:00+00:00",
        })
        self.assertEqual(connection.db_cursor.executed[0], (
            "UPDATE eval_cycles SET opens_at = %s, closes_at = %s WHERE id = %s",
            (datetime(2026, 12, 2), datetime(2026, 12, 6, 10, 30), 3),
        ))

    def test_cycle_schedule_respects_status_and_date_order(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        cycle = {"status": "open", "opens_at": datetime(2026, 12, 1), "closes_at": datetime(2026, 12, 5)}

        @contextmanager
        def fake_connection(*args):
            yield connection

        client = app.test_client()
        with client.session_transaction() as session:
            session["user_id"] = 1
        with patch("backend.core._current_user", return_value={"id": 1, "role": "super_admin"}), patch(
            "backend.routes.admin.connection", fake_connection
        ), patch("backend.routes.admin.fetch_one", return_value=cycle), patch(
            "backend.routes.admin._utcnow_naive", return_value=datetime(2026, 12, 3)
        ):
            url = "/api/admin/cycles/3/schedule"
            self.assertEqual(client.patch(url, json={"closes_at": "2026-11-30T00:00:00Z"}).status_code, 400)
            self.assertEqual(client.patch(url, json={"opens_at": "2026-12-02T00:00:00Z"}).status_code, 409)
            response = client.patch(url, json={"closes_at": "2026-12-08T00:00:00Z"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.get_json()["opens_at"], "2026-12-01T00:00:00+00:00")
            cycle["status"] = "closed"
            self.assertEqual(client.patch(url, json={"closes_at": "2026-12-08T00:00:00Z"}).status_code, 409)
        updates = [query for query, _ in connection.db_cursor.executed if query.startswith("UPDATE eval_cycles")]
        self.assertEqual(len(updates), 1)

    def test_cycle_rules_reject_evaluator_group_filters(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})

        with patch("backend.core._current_user", return_value={"id": 1, "role": "super_admin"}):
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            response = client.put(
                "/api/admin/cycles/3/rules",
                json={"rules": [{"effect": "allow", "evaluator_group": "faculty"}]},
            )

        self.assertEqual(response.status_code, 400)
        self.assertIn("Evaluator groups are no longer supported", response.get_json()["error"])

    def test_submission_review_returns_content_without_identity_or_token(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        token = "123e4567-e89b-12d3-a456-426614174000"

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch("backend.core._current_user", return_value={"id": 1, "role": "admin"}), patch(
            "backend.routes.admin.connection", fake_connection
        ), patch(
            "backend.routes.admin.fetch_one",
            side_effect=[
                {"cycle_id": 3, "target_id": 9},
                {
                    "status": "open",
                    "opens_at": now - timedelta(minutes=1),
                    "closes_at": now + timedelta(minutes=1),
                },
            ],
        ), patch(
            "backend.routes.admin.fetch_all",
            side_effect=[
                [
                    {
                        "question_id": 12,
                        "answer_value": b'"Please email evaluator@capsu.edu.ph"',
                        "score": None,
                        "prompt": "Additional comments",
                        "question_type": "text",
                    }
                ],
                [
                    {
                        "id": 44,
                        "question_id": 12,
                        "question": "Additional comments",
                        "comment_text": "evaluator@capsu.edu.ph",
                        "status": "pending",
                    }
                ],
            ],
        ) as fetch_all, patch("backend.routes.admin._audit"):
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            response = client.post(
                "/api/admin/submissions/review",
                json={"submission_token": token},
            )

        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["answers"][0]["answer"], "Please email [email redacted]")
        self.assertEqual(body["comments"][0]["comment_text"], "[email redacted]")
        self.assertNotIn(token, response.get_data(as_text=True))
        self.assertNotIn("user_id", response.get_data(as_text=True))
        self.assertTrue(all("participation" not in call.args[1] and "users" not in call.args[1] for call in fetch_all.call_args_list))

    def test_submission_delete_retracts_counts_before_cascade_delete(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        token = "123e4567-e89b-12d3-a456-426614174000"

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch("backend.core._current_user", return_value={"id": 1, "role": "admin"}), patch(
            "backend.routes.admin.connection", fake_connection
        ), patch(
            "backend.routes.admin.fetch_one",
            return_value={"cycle_id": 3, "target_id": 9},
        ), patch(
            "backend.routes.admin.fetch_all",
            return_value=[{"question_id": 12, "answer_value": b"4", "question_type": "scale"}],
        ), patch("backend.routes.admin._audit"):
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            response = client.delete(
                "/api/admin/submissions",
                json={"submission_token": token},
            )

        self.assertEqual(response.status_code, 200)
        queries = [query for query, _ in connection.db_cursor.executed]
        self.assertTrue(any("UPDATE answer_tallies SET cnt = cnt - 1" in query for query in queries))
        self.assertTrue(any("UPDATE response_counts SET total_submissions" in query for query in queries))
        self.assertTrue(any("DELETE FROM participation" in query for query in queries))

    def test_open_cycle_comments_are_visible_as_they_arrive(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        cycle = {
            "id": 3,
            "status": "open",
            "opens_at": now - timedelta(minutes=1),
            "closes_at": now + timedelta(minutes=1),
            "min_responses": 5,
        }
        comment = {
            "id": 12,
            "question_id": 12,
            "body": "Please contact me at evaluator@capsu.edu.ph",
            "status": "pending",
            "question_text": "Additional comments",
        }

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch("backend.core._current_user", return_value={"id": 1, "role": "admin"}), patch(
            "backend.routes.admin.connection",
            fake_connection,
        ), patch("backend.routes.admin.fetch_one", return_value=cycle), patch(
            "backend.routes.admin._load_cycle_target",
            return_value={"target_name": "Office Alpha"},
        ), patch("backend.routes.admin.fetch_all", return_value=[comment]), patch("backend.routes.admin._audit"):
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            response = client.get("/api/admin/comments?cycle_id=3&target_id=9")

        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(len(body["items"]), 1)
        self.assertEqual(body["items"][0]["body"], "Please contact me at [email redacted]")
        self.assertNotIn("minimum", body)

    def test_open_cycle_comments_can_be_moderated(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        comment = {
            "id": 12,
            "cycle_id": 3,
            "target_id": 9,
            "question_id": 12,
            "cycle_status": "open",
            "opens_at": now - timedelta(minutes=1),
            "closes_at": now + timedelta(minutes=1),
        }

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch("backend.core._current_user", return_value={"id": 1, "role": "admin"}), patch(
            "backend.routes.admin.connection",
            fake_connection,
        ), patch("backend.routes.admin.fetch_one", return_value=comment), patch("backend.routes.admin._audit"):
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            response = client.post(
                "/api/admin/comments/12/moderate",
                json={"status": "approved"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"status": "approved"})

    def test_open_cycle_releases_first_aggregate_without_comments_or_evaluator_identity(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        cycle = {
            "id": 3,
            "survey_id": 4,
            "name": "Current evaluation",
            "status": "open",
            "closes_at": "2099-01-01 00:00:00",
            "min_responses": 5,
        }
        survey = {
            "sections": [
                {
                    "questions": [
                        {
                            "id": 11,
                            "question_text": "Service rating",
                            "type": "rating",
                            "options": [],
                        },
                        {
                            "id": 12,
                            "question_text": "Additional comments",
                            "type": "text",
                            "options": [],
                        },
                    ],
                },
            ],
        }

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch("backend.core._current_user", return_value={"id": 1, "role": "super_admin"}), patch(
            "backend.routes.admin.connection",
            fake_connection,
        ), patch("backend.routes.admin.fetch_one", return_value=cycle), patch(
            "backend.routes.admin._load_cycle_target",
            return_value={"target_name": "Office Alpha"},
        ), patch(
            "backend.routes.admin.fetch_all",
            side_effect=[
                [{"total": 1}],
                [
                    {
                        "response_id": "private-response-id",
                        "question_id": 11,
                        "answer_value": b"4",
                        "question_score": "8.00",
                    },
                    {
                        "response_id": "private-response-id",
                        "question_id": 12,
                        "answer_value": b'"Please email me at mmestorque@capsu.edu.ph"',
                        "question_score": None,
                    },
                ],
                [
                    {
                        "response_id": "private-response-id",
                        "total_score": "8.00",
                        "mean_score": "4.00",
                        "section_scores": b'[{"section_id":1,"title":"Service","score":8.0},{"section_id":2,"title":"Comments","score":0.0}]',
                    }
                ],
                [{"option_key": 4, "count": Decimal("1")}],
                [],
            ],
        ) as fetch_all, patch(
            "backend.routes.admin._load_survey",
            return_value=survey,
        ) as load_survey, patch("backend.routes.admin._audit"):
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            response = client.get("/api/admin/results?cycle_id=3&target_id=9")

        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertTrue(body["released"])
        self.assertEqual(body["response_count"], 1)
        self.assertEqual(body["minimum"], 1)
        self.assertEqual(body["questions"][0]["distribution"][0]["count"], 1)
        self.assertIsInstance(body["questions"][0]["mean"], float)
        self.assertEqual(body["questions"][0]["mean"], 4.0)
        self.assertNotIn("comments", body["questions"][1])
        self.assertEqual(len(body["individual_responses"]), 1)
        self.assertEqual(len(body["individual_responses"][0]["answers"]), 1)
        self.assertEqual(body["individual_responses"][0]["total_score"], 8.0)
        self.assertEqual(body["individual_responses"][0]["mean_score"], 4.0)
        self.assertEqual(body["individual_responses"][0]["section_scores"][0]["score"], 8.0)
        self.assertEqual(body["individual_responses"][0]["answers"][0]["score"], 8.0)
        self.assertNotIn("Please email me", response.get_data(as_text=True))
        self.assertNotIn("private-response-id", response.get_data(as_text=True))
        self.assertNotIn("mmestorque@capsu.edu.ph", response.get_data(as_text=True))
        self.assertFalse(any("FROM comments" in call.args[1] for call in fetch_all.call_args_list))
        load_survey.assert_called_once_with(connection.db_cursor, 4)


if __name__ == "__main__":
    unittest.main()
