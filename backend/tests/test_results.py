import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import patch

from mysql.connector import IntegrityError

from backend.app import create_app
from backend.core import _load_survey


def result_report(**overrides):
    return {
        "status": "released", "weighted_mean": 4.0,
        "valid_count": 1, "excluded_count": 1, "min_completion_pct_used": 60.0,
        "warnings": {}, "module_scores": {"A": 4.0, "B": None, "C": None, "D": None},
        "module_eligible_counts": {"A": 1, "B": 0, "C": 0, "D": 0},
        "module_contributions": {"A": {"percentage_points": 80.0, "max_points": 100.0}},
        "office_performance_percentage": 80.0,
        "individual_responses": [{"mean_score": 4.0, "answers": [], "section_scores": []}],
        "section_scores": [{"section_id": 1, "title": "Service", "score": 4.0}],
        "questions": [], "comments": [],
        **overrides,
    }


def result_comment(body="Please contact me at evaluator@capsu.edu.ph", **overrides):
    return {"id": 44, "question_id": 12, "question": "Additional comments", "body": body,
            "status": "pending", **overrides}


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
    def test_public_announcement_list_uses_a_short_cache_policy(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch("backend.routes.announcements.connection", fake_connection), patch(
            "backend.routes.announcements.fetch_all", side_effect=[[], []]
        ):
            client = app.test_client()
            public_response = client.get("/api/announcements")
            private_response = client.get("/api/health")

        self.assertEqual(
            public_response.headers["Cache-Control"],
            "public, max-age=60, stale-while-revalidate=300",
        )
        self.assertEqual(private_response.headers["Cache-Control"], "no-store")

    def test_public_announcement_files_use_a_short_cache_policy(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        file = {"filename": "qr.webp", "media_type": "image/webp", "kind": "qr", "content": b"image"}

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch("backend.routes.announcements.connection", fake_connection), patch(
            "backend.routes.announcements.fetch_one", return_value=file
        ):
            response = app.test_client().get("/api/announcements/files/1")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.headers["Cache-Control"],
            "public, max-age=300, stale-while-revalidate=300",
        )

    def test_participation_report_includes_target_office_and_evaluator_roles(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        targets = [
            {
                "id": 9,
                "target_type": "office",
                "target_name": "Office Alpha",
                "target_office": "Office Alpha",
                "submitted": 1,
            },
            {
                "id": 10,
                "target_type": "director",
                "target_name": "Director Beta",
                "target_office": None,
                "submitted": 0,
            },
        ]
        evaluator_roles = [
            {"target_id": 9, "position_role": "director"},
            {"target_id": 9, "position_role": "student_leader"},
        ]

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch(
            "backend.core._current_user", return_value={"id": 1, "role": "admin"}
        ), patch("backend.routes.admin.connection", fake_connection), patch(
            "backend.routes.admin.fetch_one",
            return_value={"id": 3, "name": "Cycle", "status": "open"},
        ), patch(
            "backend.routes.admin.fetch_all",
            side_effect=[targets, evaluator_roles, [{"id": 2}, {"id": 3}]],
        ) as fetch_all:
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            response = client.get("/api/admin/participation?cycle_id=3")

        self.assertEqual(response.status_code, 200)
        items = response.get_json()["items"]
        self.assertEqual(items[0]["target_office"], "Office Alpha")
        self.assertEqual(items[0]["evaluator_roles"], ["director", "student_leader"])
        self.assertEqual(items[1]["evaluator_roles"], [])
        self.assertEqual(items[0]["eligible"], 2)
        role_query = fetch_all.call_args_list[1].args[1]
        self.assertIn("FROM participation p", role_query)
        self.assertIn("JOIN users u ON u.id = p.user_id", role_query)
        self.assertNotIn("p.user_id,", role_query)

    def test_evaluator_account_access_audit_omits_subject_id(self):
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
        self.assertEqual(audit_entry[:4], (1, "disable", "evaluator_account_access", None))

    def test_audit_log_omits_subject_identity(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        rows = [{
            "id": 12,
            "admin_email": "admin@capsu.edu.ph",
            "action": "disable",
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
        self.assertNotIn("entity_id", response.get_json()["items"][0])
        query = fetch_all.call_args.args[1]
        self.assertNotIn("JOIN users subject", query)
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


    def test_admin_cannot_access_standing(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        with patch("backend.core._current_user", return_value={"id": 2, "role": "admin"}), patch(
            "backend.routes.admin.connection"
        ) as connection:
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 2
            response = client.get("/api/admin/standing?cycle_id=3")

        self.assertEqual(response.status_code, 403)
        connection.assert_not_called()

    def test_super_admin_standing_includes_module_and_evaluator_means(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        cycle = {"id": 3, "name": "Cycle", "survey_id": 4, "status": "closed"}
        target = {"target_id": 9, "target_name": "Office Alpha"}
        survey = {"sections": []}

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch("backend.core._current_user", return_value={"id": 1, "role": "super_admin"}), patch(
            "backend.routes.admin.connection", fake_connection
        ), patch("backend.routes.admin.fetch_all", side_effect=[[cycle], [target]]) as fetch_all, patch(
            "backend.routes.admin._load_survey", return_value=survey
        ), patch("backend.routes.admin.compute_target_results", return_value=result_report()) as compute, patch(
            "backend.routes.admin._audit"
        ):
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            response = client.get("/api/admin/standing?cycle_id=3")

        self.assertEqual(response.status_code, 200)
        item = response.get_json()["items"][0]
        self.assertEqual(item["office_mean_score"], 4.0)
        self.assertEqual(item["response_count"], 1)
        self.assertEqual(item["excluded_count"], 1)
        self.assertEqual(item["section_means"], [{"section_id": 1, "title": "Service", "mean_score": 4.0}])
        self.assertEqual(item["module_means"], {"A": 4.0, "B": None, "C": None, "D": None})
        self.assertEqual(item["evaluator_means"], [{"evaluator_number": 1, "mean_score": 4.0}])
        compute.assert_called_once_with(connection.db_cursor, 3, 9, cycle=cycle, survey=survey, include_comments=False)
        self.assertTrue(all("participation" not in call.args[1] for call in fetch_all.call_args_list))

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

    def test_admin_submission_review_does_not_expose_a_roster(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        with patch("backend.core._current_user", return_value={"id": 1, "role": "admin"}), patch(
            "backend.routes.admin.connection"
        ) as connection:
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            response = client.get("/api/admin/submissions?cycle_id=3&target_id=9")
        self.assertEqual(response.status_code, 410)
        connection.assert_not_called()

    def test_admin_cannot_toggle_response_by_evaluator_account(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        with patch("backend.core._current_user", return_value={"id": 1, "role": "admin"}), patch(
            "backend.routes.admin.connection"
        ) as connection:
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            response = client.patch("/api/admin/submissions/response-status", json={
                "cycle_id": 3, "target_id": 9, "evaluator_id": 7, "enabled": False,
            })
        self.assertEqual(response.status_code, 410)
        connection.assert_not_called()

    def test_super_admin_submission_list_shows_only_released_responses(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        cycle = {"id": 3, "status": "closed", "survey_id": 4}

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch("backend.core._current_user", return_value={"id": 1, "role": "super_admin"}), patch(
            "backend.routes.admin.connection", fake_connection
        ), patch("backend.routes.admin.load_result_cycle", return_value=cycle), patch(
            "backend.routes.admin._load_cycle_target", return_value={"target_name": "Office Alpha"}
        ), patch("backend.routes.admin.compute_target_results", return_value=result_report()) as compute, patch(
            "backend.routes.admin._audit"
        ):
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            response = client.get("/api/admin/super-admin/submissions?cycle_id=3&target_id=9")

        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["items"], [{
            "evaluator_number": 1, "submitted": True, "response_enabled": True,
            "total_score": None, "mean_score": 4.0,
        }])
        self.assertEqual(body["excluded_count"], 1)
        self.assertEqual(body["office_mean"], 4.0)
        self.assertEqual(body["module_means"], {"A": 4.0, "B": None, "C": None, "D": None})
        self.assertEqual(body["module_eligible_counts"], {"A": 1, "B": 0, "C": 0, "D": 0})
        self.assertEqual(body["office_performance_percentage"], 80.0)
        self.assertEqual(body["module_contributions"]["A"], {"percentage_points": 80.0, "max_points": 100.0})
        compute.assert_called_once_with(
            connection.db_cursor, 3, 9, cycle=cycle, include_comments=False,
        )

    def test_super_admin_can_view_anonymous_comments_for_an_office(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        report = result_report(comments=[result_comment(), result_comment("Hidden comment", status="hidden")])

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch("backend.core._current_user", return_value={"id": 1, "role": "super_admin"}), patch(
            "backend.routes.admin.connection", fake_connection
        ), patch("backend.routes.admin.load_result_cycle", return_value={"id": 3}), patch(
            "backend.routes.admin._load_cycle_target", return_value={"target_name": "Office Alpha"}
        ), patch("backend.routes.admin.compute_target_results", return_value=report), patch("backend.routes.admin._audit"):
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            response = client.get("/api/admin/super-admin/comments?cycle_id=3&target_id=9")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["items"], [
            {"question": "Additional comments", "body": "Please contact me at [email redacted]"},
        ])

    def test_comment_analysis_uses_visible_comments_during_open_cycle(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        report = result_report(comments=[
            result_comment("Approved feedback", status="approved"),
            result_comment("Pending feedback", status="pending"),
            result_comment("Hidden feedback", status="hidden"),
        ])
        analysis = {
            "comment_count": 2,
            "sentiment": [{"label": "Positive", "count": 2, "percentage": 100.0}],
            "themes": [],
        }

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch("backend.core._current_user", return_value={"id": 1, "role": "super_admin"}), patch(
            "backend.routes.admin.connection", fake_connection
        ), patch(
            "backend.routes.admin.load_result_cycle", return_value={"id": 3, "status": "open"}
        ), patch(
            "backend.routes.admin._load_cycle_target", return_value={"target_name": "Office Alpha"}
        ), patch(
            "backend.routes.admin.compute_target_results", return_value=report
        ), patch(
            "backend.routes.admin.analyze_comments", return_value=analysis
        ) as analyze, patch("backend.routes.admin._audit"):
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            response = client.get(
                "/api/admin/super-admin/comment-analysis?cycle_id=3&target_id=9"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), analysis)
        analyze.assert_called_once_with(["Approved feedback", "Pending feedback"])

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

    def test_regular_admin_cannot_use_token_to_decrypt_submission(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        with patch("backend.core._current_user", return_value={"id": 1, "role": "admin"}):
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            response = client.post("/api/admin/submissions/review", json={
                "submission_token": "123e4567-e89b-12d3-a456-426614174000",
            })
        self.assertEqual(response.status_code, 403)

    def test_submission_review_returns_content_without_identity_or_token(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        token = "123e4567-e89b-12d3-a456-426614174000"
        report = result_report(comments=[result_comment("evaluator@capsu.edu.ph")])

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch("backend.core._current_user", return_value={"id": 1, "role": "super_admin"}), patch(
            "backend.routes.admin.connection", fake_connection
        ), patch("backend.routes.admin.fetch_one", return_value={"cycle_id": 3, "target_id": 9, "score_link_token": "a" * 64}) as fetch, patch(
            "backend.routes.admin.compute_target_results", return_value=report
        ) as compute, patch("backend.routes.admin._audit"):
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            denied = client.post("/api/admin/submissions/review", json={"response_id": token})
            self.assertEqual(denied.status_code, 400)
            response = client.post("/api/admin/submissions/review", json={"response_id": token, "purpose": "abuse"})
            moderated = client.post("/api/admin/submissions/review", json={
                "response_id": token, "purpose": "abuse", "action": "hide_comments",
            })

        self.assertEqual(moderated.status_code, 200)
        self.assertIn(
            ("UPDATE comments SET status = 'hidden' WHERE submission_token = %s", ("a" * 64,)),
            connection.db_cursor.executed,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["comments"][0]["comment_text"], "[email redacted]")
        self.assertNotIn(token, response.get_data(as_text=True))
        self.assertNotIn("user_id", response.get_data(as_text=True))
        self.assertNotIn("participation", fetch.call_args.args[1])
        with app.app_context():
            compute.assert_called_once_with(connection.db_cursor, 3, 9, submission_link="a" * 64)

    def test_legacy_submission_delete_cannot_remove_anonymous_responses(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        with patch("backend.core._current_user", return_value={"id": 1, "role": "admin"}), patch(
            "backend.routes.admin.connection"
        ) as connection:
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            response = client.delete("/api/admin/submissions", json={
                "submission_token": "123e4567-e89b-12d3-a456-426614174000",
            })
        self.assertEqual(response.status_code, 410)
        connection.assert_not_called()

    def test_admin_comments_require_released_results(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        reports = [
            result_report(status="no_valid_responses", comments=[]),
            result_report(comments=[result_comment(), result_comment("Approved", status="approved")]),
        ]

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch("backend.core._current_user", return_value={"id": 1, "role": "admin"}), patch(
            "backend.routes.admin.connection", fake_connection
        ), patch("backend.routes.admin.load_result_cycle", return_value={"id": 3}), patch(
            "backend.routes.admin._load_cycle_target", return_value={"target_name": "Office Alpha"}
        ), patch("backend.routes.admin.compute_target_results", side_effect=reports), patch("backend.routes.admin._audit"):
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            before = client.get("/api/admin/comments?cycle_id=3&target_id=9")
            after = client.get("/api/admin/comments?cycle_id=3&target_id=9")

        self.assertEqual(before.status_code, 200)
        self.assertEqual(before.get_json(), {"items": [], "status": "no_valid_responses"})
        self.assertEqual(after.status_code, 200)
        self.assertEqual([row["body"] for row in after.get_json()["items"]], ["Please contact me at [email redacted]"])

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
                "/api/admin/comments/123e4567-e89b-42d3-a456-426614174000/moderate",
                json={"status": "approved"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"status": "approved"})

    def test_results_preserve_release_status_and_do_not_expose_comment_ids(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        reports = [
            result_report(status="no_valid_responses", weighted_mean=None, valid_count=0,
                          individual_responses=[], section_scores=[]),
            result_report(comments=[result_comment()]),
        ]

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch("backend.core._current_user", return_value={"id": 1, "role": "super_admin"}), patch(
            "backend.routes.admin.connection", fake_connection
        ), patch("backend.routes.admin.load_result_cycle", return_value={"id": 3, "name": "Cycle"}), patch(
            "backend.routes.admin._load_cycle_target", return_value={"target_name": "Office Alpha"}
        ), patch("backend.routes.admin.compute_target_results", side_effect=reports), patch("backend.routes.admin._audit"):
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            before = client.get("/api/admin/results?cycle_id=3&target_id=9").get_json()
            after = client.get("/api/admin/results?cycle_id=3&target_id=9").get_json()

        self.assertFalse(before["released"])
        self.assertEqual(before["response_count"], 0)
        self.assertEqual(before["individual_response_count"], 0)
        self.assertNotIn("individual_responses", before)
        self.assertEqual(before["comments"], [])
        self.assertTrue(after["released"])
        self.assertEqual(after["weighted_mean"], 4.0)
        self.assertEqual(after["individual_response_count"], 1)
        self.assertNotIn("individual_responses", after)
        self.assertEqual(after["comments"], [
            {"question": "Additional comments", "body": "Please contact me at [email redacted]"},
        ])

    def test_individual_result_answers_are_loaded_separately(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = ResultsConnection()
        answers = [{"mean_score": 4.0, "answers": [{"question": "Service", "answer": 4, "score": 4.0}]}]

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch("backend.core._current_user", return_value={"id": 1, "role": "super_admin"}), patch(
            "backend.routes.admin.connection", fake_connection
        ), patch("backend.routes.admin.load_result_cycle", return_value={"id": 3, "name": "Cycle"}), patch(
            "backend.routes.admin._load_cycle_target", return_value={"target_name": "Office Alpha"}
        ), patch(
            "backend.routes.admin.compute_target_results",
            return_value={"individual_responses": answers},
        ), patch("backend.routes.admin._audit"):
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 1
            response = client.get(
                "/api/admin/results/individual-responses?cycle_id=3&target_id=9"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"items": answers})


if __name__ == "__main__":
    unittest.main()
