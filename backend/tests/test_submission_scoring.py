import sqlite3
import unittest
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal
from unittest.mock import patch

from backend.app import create_app
from backend.routes.evaluator import _eligible_targets
from backend.response_crypto import seal, unseal


class SubmissionCursor:
    lastrowid = 77

    def __init__(self):
        self.executed = []
        self.batch_executed = []

    def execute(self, query, parameters=()):
        self.executed.append((query, parameters))

    def executemany(self, query, parameters):
        self.batch_executed.append((query, list(parameters)))

    def close(self):
        pass


class SubmissionConnection:
    def __init__(self):
        self.db_cursor = SubmissionCursor()
        self.committed = False

    def cursor(self, dictionary=False):
        return self.db_cursor

    def start_transaction(self):
        pass

    def commit(self):
        self.committed = True

    def rollback(self):
        self.committed = False


class EvaluationScoringPersistenceTests(unittest.TestCase):
    def test_submit_persists_anonymous_answer_and_section_scores(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        connection = SubmissionConnection()
        cycle = {
            "id": 3,
            "survey_id": 4,
            "status": "open",
            "opens_at": datetime(2026, 1, 1),
            "closes_at": datetime(2027, 1, 1),
        }
        survey = {
            "status": "published",
            "sections": [
                {
                    "id": 10,
                    "title": "Service",
                    "questions": [
                        {
                            "id": 1,
                            "type": "scale",
                            "required": True,
                            "scale_min": 1,
                            "scale_max": 5,
                            "score_weight": Decimal("2.00"),
                            "options": [],
                        },
                        {
                            "id": 2,
                            "type": "single_choice",
                            "required": True,
                            "options": [{"id": 21, "label": "Option", "points": Decimal("2.50")}],
                        },
                    ],
                },
                {
                    "id": 20,
                    "title": "Support",
                    "questions": [
                        {
                            "id": 3,
                            "type": "yes_no",
                            "required": True,
                            "score_weight": Decimal("3.00"),
                            "options": [],
                        }
                    ],
                },
            ],
        }

        @contextmanager
        def fake_connection(*args):
            yield connection

        with patch("backend.core._current_user", return_value={"id": 7, "role": "evaluator"}), patch(
            "backend.routes.evaluator.connection", fake_connection
        ), patch(
            "backend.routes.evaluator.fetch_one", side_effect=[cycle, None]
        ), patch(
            "backend.routes.evaluator._cycle_is_open", return_value=True
        ), patch(
            "backend.routes.evaluator._eligible_targets", return_value=[{"target_id": 9}]
        ), patch(
            "backend.routes.evaluator._load_survey", return_value=survey
        ):
            client = app.test_client()
            with client.session_transaction() as session:
                session["user_id"] = 7
            response = client.post(
                "/api/evaluator/submit",
                json={"cycle_id": 3, "target_id": 9, "answers": {"1": 4, "2": 21, "3": True}},
            )

        self.assertEqual(response.status_code, 201)
        response_body = response.get_json()
        self.assertEqual(response_body["status"], "submitted")
        self.assertEqual(response_body["total_score"], 13.5)
        self.assertEqual(response_body["mean_score"], 2.25)
        self.assertEqual(
            [section["score"] for section in response_body["section_scores"]],
            [3.5, 1.0],
        )
        self.assertEqual(response_body["question_scores"], {
            "1": 8.0,
            "2": 2.5,
            "3": 3.0,
        })
        self.assertTrue(connection.committed)

        queries = connection.db_cursor.executed
        score_insert = next(
            parameters
            for query, parameters in queries
            if "INSERT INTO evaluator_response_scores" in query
        )
        self.assertEqual(len(score_insert), 6)
        with app.app_context():
            saved_scores = unseal("scores", score_insert[4])
        self.assertEqual(saved_scores["total_score"], 13.5)
        self.assertEqual(saved_scores["mean_score"], 2.25)
        self.assertEqual(saved_scores["section_count"], 2)
        self.assertEqual([section["score"] for section in saved_scores["section_scores"]], [3.5, 1.0])

        answer_insert = next(
            parameters
            for query, parameters in connection.db_cursor.batch_executed
            if "INSERT INTO evaluator_answers" in query
        )
        self.assertTrue(all(len(answer) == 4 and answer[0] == score_insert[0] for answer in answer_insert))
        with app.app_context():
            self.assertEqual([unseal("answer", answer[2])["score"] for answer in answer_insert], [8.0, 2.5, 3.0])
        participation_insert = next(
            parameters for query, parameters in queries if "INSERT INTO participation" in query
        )
        self.assertEqual(participation_insert, (7, 3, 9))
        self.assertRegex(score_insert[1], r"^[0-9a-f]{64}$")
        self.assertNotIn(score_insert[0], participation_insert)
        self.assertNotIn(score_insert[1], participation_insert)
        self.assertTrue(
            any("INSERT IGNORE INTO cycle_targets" in query for query, _ in queries)
        )
        self.assertFalse(any("submission_token" in query for query, _ in connection.db_cursor.batch_executed))
        self.assertNotIn("response_id", response.get_json())


class EvaluationTargetAccessTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        self.connection = SubmissionConnection()
        self.user = {"id": 7, "role": "evaluator", "campus_id": 2, "is_central_staff": 0}
        self.target = {
            "target_id": 9,
            "target_type": "director",
            "campus_id": 5,
            "is_central": 0,
            "office_head_name": None,
            "target_name": "Office Alpha",
            "campus_name": "Remote Campus",
        }

    @contextmanager
    def fake_connection(self, *args):
        yield self.connection

    def authenticated_client(self):
        client = self.app.test_client()
        with client.session_transaction() as session:
            session["user_id"] = self.user["id"]
        return client

    def test_matrix_uses_office_head_names_and_ignores_membership(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.create_function("CONCAT", 2, lambda left, right: f"{left}{right}")
        db.executescript("""
            CREATE TABLE targets (id INT, office_head_name TEXT);
            CREATE TABLE campuses (id INT, name TEXT, active INT);
            CREATE TABLE central_offices (id INT, office_name TEXT, office_head_name TEXT);
            INSERT INTO central_offices VALUES (1,'HR','Office head');
            CREATE TABLE target_catalog (
                id INT, target_type TEXT, campus_id INT, is_central INT,
                name TEXT, code TEXT, active INT
            );
            CREATE TABLE user_office_assignments (user_id INT, target_id INT, assignment_role TEXT);
            CREATE TABLE evaluation_role_targets (
                evaluator_role TEXT, target_id INT, evaluator_scope TEXT,
                access_condition TEXT, exclude_assigned_target INT
            );
            INSERT INTO targets VALUES (1,'Dr. Rosel L. Dionio'),(2,NULL),(3,NULL),(4,NULL),(5,NULL),(6,NULL),(7,NULL);
            INSERT INTO campuses VALUES (2,'Home',1),(3,'Other',1),(4,'Inactive',0);
            INSERT INTO target_catalog VALUES
                (1,'director',2,0,'Assigned','A',1),
                (2,'director',2,0,'Unlisted','B',1),
                (3,'office',2,0,'Member','CENTRAL_OFFICE_1',1),
                (4,'satellite_college_director',3,0,'Other campus','D',1),
                (5,'campus_administrator',2,0,'Home campus','E',1),
                (6,'campus_administrator',4,0,'Inactive campus','F',1),
                (7,'director',2,0,'Inactive target','G',0);
            INSERT INTO user_office_assignments VALUES (7,1,'member'),(7,3,'member');
            INSERT INTO evaluation_role_targets VALUES
                ('director',1,'any','any',1),('director',3,'any','member',0),
                ('director',4,'campus','same_campus',0),('director',5,'campus','same_campus',0),
                ('director',6,'campus','same_campus',0),('director',7,'any','any',0);
        """)

        def fetch_matrix(cursor, query, params):
            return list(db.execute(query.replace("LEFT(tc.code, 15)", "substr(tc.code, 1, 15)").replace("%s", "?"), params))

        user = {**self.user, "position_role": "director"}
        with patch("backend.routes.evaluator.fetch_all", side_effect=fetch_matrix):
            self.assertEqual({row["target_id"] for row in _eligible_targets(None, user)}, {1, 3, 5})
            office = _eligible_targets(None, user, 3)[0]
            self.assertEqual((office["target_name"], office["office_head_name"], office["campus_name"]),
                             ("HR", "Office head", "Central Office"))
            head = {**user, "first_name": "Rosel", "last_name": "Dionio"}
            self.assertEqual(_eligible_targets(None, head, 1), [])
            self.assertEqual([row["target_id"] for row in _eligible_targets(None, user, 1)], [1])
            self.assertEqual([row["target_id"] for row in _eligible_targets(None, user, 5)], [5])
            self.assertEqual([row["target_id"] for row in _eligible_targets(None, {**user, "campus_id": 28})], [1, 3])
            self.assertEqual([row["target_id"] for row in _eligible_targets(None, {**user, "id": 8}, 3)], [3])
            for role in ("teaching_faculty", "student_leader"):
                db.executemany(
                    "INSERT INTO evaluation_role_targets VALUES (?, ?, 'any', 'any', 0)",
                    [(role, target_id) for target_id in (4, 5, 6)],
                )
                campus_user = {**user, "position_role": role}
                self.assertEqual([row["target_id"] for row in _eligible_targets(None, campus_user)], [5])
                self.assertEqual(_eligible_targets(None, campus_user, 4), [])

    def test_target_list_uses_matrix_results(self):
        with patch("backend.core._current_user", return_value=self.user), patch(
            "backend.routes.evaluator.connection", self.fake_connection
        ), patch("backend.routes.evaluator.fetch_all", return_value=[]), patch(
            "backend.routes.evaluator._eligible_targets", return_value=[self.target]
        ) as lookup:
            response = self.authenticated_client().get("/api/evaluator/targets")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["evaluator_id"], self.user["id"])
        self.assertEqual(response.get_json()["cycles"], [])
        self.assertEqual([item["target_id"] for item in response.get_json()["targets"]], [9])
        self.assertEqual(response.get_json()["submitted"], [])
        lookup.assert_called_once_with(self.connection.db_cursor, self.user)

    def test_target_list_reads_submission_statuses_in_one_query(self):
        cycles = [
            {"cycle_id": 3, "cycle_name": "First", "opens_at": None, "closes_at": None, "survey_id": 1},
            {"cycle_id": 4, "cycle_name": "Second", "opens_at": None, "closes_at": None, "survey_id": 1},
        ]
        submitted_rows = [
            {"cycle_id": 3, "target_id": 9},
            {"cycle_id": 4, "target_id": 65},
            {"cycle_id": 4, "target_id": 999},
        ]
        targets = [{**self.target, "target_id": target_id} for target_id in range(9, 66)]
        with patch("backend.core._current_user", return_value=self.user), patch(
            "backend.routes.evaluator.connection", self.fake_connection
        ), patch("backend.routes.evaluator.fetch_all", side_effect=[cycles, submitted_rows]) as fetch_all, patch(
            "backend.routes.evaluator._eligible_targets", return_value=targets
        ), patch("backend.routes.evaluator._cycle_is_open", return_value=True):
            response = self.authenticated_client().get("/api/evaluator/targets")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["cycles"], [{"cycle_id": 3}, {"cycle_id": 4}])
        self.assertEqual([item["target_id"] for item in response.get_json()["targets"]], list(range(9, 66)))
        self.assertEqual(response.get_json()["submitted"], submitted_rows[:2])
        self.assertEqual(fetch_all.call_count, 2)
        submitted_query = fetch_all.call_args_list[1].args[1]
        self.assertIn("FROM participation", submitted_query)
        self.assertEqual(fetch_all.call_args_list[1].args[2], (self.user["id"], 3, 4))

    def test_receipt_lookup_confirms_only_recorded_participation_without_receipt_storage(self):
        from mysql.connector import ProgrammingError

        payload = {"cycle_id": 3, "target_id": 9, "request_id": "12345678-1234-4234-8234-123456789abc"}
        with patch("backend.core._current_user", return_value=self.user), patch(
            "backend.routes.evaluator.connection", self.fake_connection
        ), patch(
            "backend.routes.evaluator.fetch_one",
            side_effect=[ProgrammingError(errno=1146), {"recorded": 1}, ProgrammingError(errno=1146), None],
        ) as lookup:
            client = self.authenticated_client()
            confirmed = client.post("/api/evaluator/submission-receipt", json=payload)
            missing = client.post("/api/evaluator/submission-receipt", json=payload)

        self.assertEqual(confirmed.status_code, 200)
        self.assertEqual(confirmed.get_json(), {"status": "submitted"})
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(lookup.call_args_list[1].args[2], (self.user["id"], 3, 9))

    def test_form_and_submission_reject_targets_missing_from_matrix(self):
        cycle = {"id": 3, "survey_id": 4, "status": "open"}
        with patch("backend.core._current_user", return_value=self.user), patch(
            "backend.routes.evaluator.connection", self.fake_connection
        ), patch("backend.routes.evaluator.fetch_one", return_value=cycle), patch(
            "backend.routes.evaluator._cycle_is_open", return_value=True
        ), patch("backend.routes.evaluator._eligible_targets", return_value=[]) as lookup:
            client = self.authenticated_client()
            form = client.get("/api/evaluator/targets/9/form?cycle_id=3")
            submission = client.post("/api/evaluator/submit", json={"cycle_id": 3, "target_id": 9, "answers": {}})

        self.assertEqual(form.status_code, 403)
        self.assertEqual(submission.status_code, 403)
        self.assertEqual([call.args[-1] for call in lookup.call_args_list], [9, 9])
        self.assertFalse(self.connection.committed)

    def test_submit_rejects_a_second_evaluation_for_the_same_target_and_cycle(self):
        cycle = {"id": 3, "survey_id": 4, "status": "open"}
        with patch("backend.core._current_user", return_value=self.user), patch(
            "backend.routes.evaluator.connection", self.fake_connection
        ), patch("backend.routes.evaluator.fetch_one", side_effect=[cycle, {"id": 12}]), patch(
            "backend.routes.evaluator._cycle_is_open", return_value=True
        ), patch("backend.routes.evaluator._eligible_targets", return_value=[self.target]):
            response = self.authenticated_client().post(
                "/api/evaluator/submit", json={"cycle_id": 3, "target_id": 9, "answers": {}},
            )

        self.assertEqual(response.status_code, 409)
        self.assertIn("already submitted", response.get_json()["error"])
        self.assertFalse(self.connection.committed)


class EvaluationSubmissionReviewTests(unittest.TestCase):
    def test_account_based_answer_lookup_is_disabled(self):
        app = create_app({"SECRET_KEY": "test-secret", "TESTING": True})
        client = app.test_client()
        with client.session_transaction() as session:
            session["user_id"] = 7
        with patch("backend.core._current_user", return_value={"id": 7, "role": "evaluator"}), patch(
            "backend.routes.evaluator.connection"
        ) as connection:
            response = client.get("/api/evaluator/submissions?cycle_id=3&target_id=9")
        self.assertEqual(response.status_code, 410)
        connection.assert_not_called()
