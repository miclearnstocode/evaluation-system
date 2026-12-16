import json
import unittest
from decimal import Decimal
from unittest.mock import patch

from backend.app import create_app
from backend.core import ApiError
from backend.response_crypto import seal
from backend.target_results import completion_percentage, compute_target_results


class TargetResultsTests(unittest.TestCase):
    def setUp(self):
        app = create_app({"SECRET_KEY": "test", "TESTING": True})
        context = app.app_context()
        context.push()
        self.addCleanup(context.pop)
        self.cycle = {"survey_id": 1, "min_responses": 1, "min_completion_pct": Decimal("60.00")}

    def question(self, id, weight=1, kind="scale", options=None):
        return {"id": id, "type": kind, "question_text": f"Indicator {id}",
                "score_weight": Decimal(str(weight)), "options": options or []}

    def report(self, answers, *, questions=None, sections=None, comments=None, broken=False, broken_comments=False):
        if sections is None:
            sections = [{"id": 1, "title": "Service", "questions": (
                questions if questions is not None else [self.question(i) for i in range(1, 6)]
            )}]
        envelopes = [{"submission_token": bytearray(token, "ascii")} for token in answers]
        encrypted_answers = [
            {"submission_token": bytearray(token, "ascii"), "question_id": question_id,
             "answer_payload": seal("answer", {"value": answer, "score": 999})}
            for token, response in answers.items()
            for question_id, answer in response.items()
        ]
        if broken:
            encrypted_answers.append({"submission_token": next(iter(answers)), "question_id": 5,
                                      "answer_payload": "v1:bad"})
        comment_rows = [
            {"id": i, "submission_token": token, "question_id": 99, "question": "Feedback",
             "status": "pending", "comment_text": seal("comment", comment)}
            for i, (token, comment) in enumerate(comments or [], start=1)
        ]
        if broken_comments:
            comment_rows.append({
                "id": 99, "submission_token": next(iter(answers)), "question_id": 99, "question": "Feedback",
                "status": "pending", "comment_text": seal("answer", {"value": 1}),
            })

        def rows(cursor, query, params):
            self.assertNotIn("participation", query)
            self.assertNotIn("response_counts", query)
            self.assertNotIn("score_payload", query)
            if "FROM evaluator_response_scores" in query:
                self.assertEqual(params, (1, 2))
                return envelopes
            if "FROM evaluator_answers" in query:
                self.assertEqual(params, (1, 2))
                return encrypted_answers
            self.assertIn("FROM comments", query)
            self.assertEqual(params, (1, 2, 1))
            return comment_rows
        with patch("backend.target_results.fetch_all", side_effect=rows):
            return compute_target_results(
                None, 1, 2, cycle=self.cycle, survey={"sections": sections},
            )

    def test_exact_completion_boundaries_with_five_and_thirty_eight_questions(self):
        for size, insufficient, valid in [(5, 2, 3), (38, 22, 23)]:
            with self.subTest(size=size):
                result = self.report(
                    {"excluded": dict.fromkeys(range(1, insufficient + 1), 5),
                     "valid": dict.fromkeys(range(1, valid + 1), 1)},
                    questions=[self.question(i) for i in range(1, size + 1)],
                )
                self.assertEqual(result["status"], "released")
                self.assertEqual(result["valid_count"], 1)
                self.assertEqual(result["excluded_count"], 1)
                self.assertEqual(result["weighted_mean"], 1.0)

    def test_missing_and_not_applicable_do_not_change_denominator_or_mean(self):
        result = self.report({"three": {1: 4, 2: 5, 3: 3, 4: "N/A"}, "two": {1: 1, 2: 1, 3: "", 4: "N/A"}})
        self.assertEqual(result["valid_count"], 1)
        self.assertEqual(result["excluded_count"], 1)
        self.assertEqual(result["weighted_mean"], 4.0)
        self.assertEqual(result["questions"][3]["distribution"], [])

    def test_weighted_means_renormalize_and_pool_rated_answers(self):
        self.cycle["min_completion_pct"] = Decimal("50")
        result = self.report(
            {"first": {1: 1, 2: "N/A", 3: 5}, "second": {1: 2, 2: 4, 3: 4, 4: 4}},
            sections=[
                {"id": 1, "title": "Service", "questions": [self.question(1, 1), self.question(2, 4)]},
                {"id": 2, "title": "Coordination", "questions": [self.question(3, 3), self.question(4, 1)]},
            ],
        )
        self.assertEqual(result["weighted_mean"], 3.85)  # 50 points / 13 weight
        self.assertCountEqual([r["mean_score"] for r in result["individual_responses"]], [4.0, 3.78])
        self.assertEqual([r["score"] for r in result["section_scores"]], [3.17, 4.43])

    def test_module_scores_pool_section_weights_and_preserve_the_release_gate(self):
        sections = [
            {"id": 1, "title": "Responsiveness and Timeliness", "questions": [self.question(1, 1)]},
            {"id": 2, "title": "Quality of Service", "questions": [self.question(2, 3)]},
            {"id": 3, "title": "Transformational Leadership Style", "questions": [self.question(3)]},
            {"id": 4, "title": "Module C â€” Office Operations", "questions": [self.question(4)]},
            {"id": 5, "title": "Overall Satisfaction", "questions": [self.question(5)]},
            {"id": 6, "title": "Additional Comments", "questions": [self.question(6, kind="text")]},
        ]
        data = {"rated": {1: 1, 2: 5, 3: 2, 4: "N/A", 5: 3, 6: "Feedback"}}
        result = self.report(data, sections=sections)
        self.assertEqual(result["module_scores"], {"A": 4.0, "B": 2.0, "C": None, "D": 3.0})
        self.assertEqual(result["module_eligible_counts"], {"A": 1, "B": 1, "C": 0, "D": 1})
        self.assertEqual(result["weighted_mean"], 3.14)
        self.assertEqual(result["office_performance_percentage"], 62.86)
        self.assertEqual(result["module_contributions"], {
            "A": {"percentage_points": 45.71, "max_points": 57.14},
            "B": {"percentage_points": 17.14, "max_points": 42.86},
        })
        self.assertEqual(result["individual_responses"][0]["mean_score"], 3.14)

        for satisfaction in (1, 5):
            with self.subTest(satisfaction=satisfaction):
                full = self.report(
                    {"rated": {1: 1, 2: 5, 3: 2, 4: 5, 5: satisfaction, 6: "Feedback"}},
                    sections=sections,
                )
                self.assertEqual(full["module_scores"]["D"], satisfaction)
                self.assertEqual(full["weighted_mean"], 3.7)
                self.assertEqual(full["office_performance_percentage"], 74.0)
                self.assertEqual(full["module_contributions"], {
                    "A": {"percentage_points": 32.0, "max_points": 40.0},
                    "B": {"percentage_points": 12.0, "max_points": 30.0},
                    "C": {"percentage_points": 30.0, "max_points": 30.0},
                })
                self.assertEqual(full["individual_responses"][0]["mean_score"], 3.7)

        self.cycle["min_completion_pct"] = 0
        satisfaction_only = self.report({"rated": {5: 5}}, sections=sections)
        self.assertEqual(satisfaction_only["module_scores"]["D"], 5)
        self.assertIsNone(satisfaction_only["weighted_mean"])
        self.assertIsNone(satisfaction_only["office_performance_percentage"])

    def test_completion_is_independent_for_each_evaluators_performance_modules(self):
        sections = [
            {"id": module, "title": f"Module {module}", "questions": [
                self.question(index) for index in range(start, start + 5)
            ]}
            for module, start in [("A", 1), ("B", 6), ("C", 11)]
        ]
        sections.append({"id": "D", "title": "Overall Satisfaction", "questions": [self.question(16)]})
        answers = {
            "first": {1: 5, 2: 5, 3: "N/A", 6: 1, 7: 1, 8: 1, 11: 5, 12: 5, 13: 5, 16: 2},
            "second": {1: 4, 2: 4, 3: 4, 6: 5, 7: 5, 16: 4},
            "neither": {1: 5, 2: 5, 6: 5, 7: 5, 11: 5, 12: 5, 16: 5},
        }
        report = self.report(answers, sections=sections)
        self.assertEqual((report["valid_count"], report["excluded_count"]), (2, 1))
        self.assertEqual(report["module_scores"], {"A": 4.0, "B": 1.0, "C": 5.0, "D": 3.0})
        self.assertEqual(report["module_eligible_counts"], {"A": 1, "B": 1, "C": 1, "D": 2})
        self.assertEqual(report["weighted_mean"], 3.4)
        first, second = report["individual_responses"]
        self.assertEqual(first["mean_score"], 3.0)
        self.assertIsNone(first["answers"][0]["score"])
        self.assertEqual(second["mean_score"], 4.0)
        self.assertEqual(report["questions"][0]["distribution"], [{"value": 4, "label": "4", "count": 1}])


    def test_threshold_changes_results_without_changing_answers(self):
        data = {"three": {1: 1, 2: 2, 3: 3}, "full": dict.fromkeys(range(1, 6), 1)}
        for threshold, expected_count in [(100, 1), (Decimal("60.01"), 1), (60, 2), (0, 2)]:
            with self.subTest(threshold=threshold):
                self.cycle["min_completion_pct"] = threshold
                self.assertEqual(self.report(data)["valid_count"], expected_count)
        self.cycle["min_completion_pct"] = 0
        self.assertEqual(self.report({"empty": {}})["valid_count"], 1)

    def test_one_qualifying_response_releases_results_and_hides_excluded_comments(self):
        # Existing cycles may still contain the old setting in the database.
        self.cycle["min_responses"] = 5
        sections = [{"id": 1, "title": "Module A", "questions": [self.question(i) for i in range(1, 6)]}]
        data = {"valid0": {1: 1, 2: 1, 3: 1}, "excluded0": {1: 5}, "excluded1": {1: 5, 2: 5}}
        comments = [("valid0", "Released comment"), ("excluded0", "Private excluded comment")]
        released = self.report(data, sections=sections, comments=comments)
        self.assertEqual((released["status"], released["valid_count"], released["excluded_count"]),
                         ("released", 1, 2))
        self.assertEqual(released["weighted_mean"], 1.0)
        self.assertEqual(released["module_scores"], {"A": 1.0, "B": None, "C": None, "D": None})
        self.assertEqual([c["body"] for c in released["comments"]], ["Released comment"])
        encoded = json.dumps(released)
        for private in ("submission_token", "response_id", "score_link_token", "user_id",
                        "created_at", "valid0", "excluded0", "Private excluded"):
            self.assertNotIn(private, encoded)

        excluded = self.report({"excluded0": {1: 5}}, sections=sections, comments=comments)
        self.assertEqual(excluded["status"], "no_valid_responses")
        self.assertIsNone(excluded["weighted_mean"])
        for key in ("section_scores", "module_scores", "questions", "individual_responses", "comments"):
            self.assertFalse(excluded[key])

    def test_no_scored_questions_zero_weights_and_bad_ciphertext(self):
        empty = self.report({"text": {1: "Comment"}}, questions=[self.question(1, kind="text")])
        self.assertEqual(empty["status"], "no_scored_questions")
        self.assertIsNone(empty["weighted_mean"])
        zero = self.report({"zero": {1: 1}}, questions=[self.question(1, 0)])
        self.assertEqual(zero["warnings"]["zero_weight_responses"], 1)
        self.assertEqual(zero["valid_count"], 1)
        self.assertIsNone(zero["weighted_mean"])
        self.assertEqual(zero["individual_responses"], [])
        broken = self.report({"partial": {1: 1, 2: 1}}, broken=True)
        self.assertEqual(broken["warnings"]["unreadable_answers"], 1)
        self.assertEqual(broken["valid_count"], 0)

    def test_unreadable_comment_is_skipped_without_hiding_valid_results(self):
        result = self.report(
            {"valid": dict.fromkeys(range(1, 6), 3)},
            comments=[("valid", "Readable comment")],
            broken_comments=True,
        )
        self.assertEqual(result["weighted_mean"], 3.0)
        self.assertEqual(result["warnings"]["unreadable_comments"], 1)
        self.assertEqual([row["body"] for row in result["comments"]], ["Readable comment"])

    def test_choice_points_use_question_weights_and_multi_choice_points_are_summed(self):
        options = [{"id": 11, "option_key": "0", "label": "No", "points": Decimal("2")},
                   {"id": 12, "option_key": "1", "label": "Yes", "points": Decimal("5")}]
        result = self.report(
            {"choices": {1: 0, 2: 12, 3: [11, 12]}},
            questions=[self.question(1, 2, "yes_no", options),
                       self.question(2, 1, "single_choice", options),
                       self.question(3, 2, "multi_choice", options)],
        )
        self.assertEqual(result["weighted_mean"], 4.6)
        self.assertEqual(result["questions"][0]["mean"], 2.0)

    def test_threshold_validation(self):
        for value in (-1, 101, "nan", True, "60.001", None):
            with self.subTest(value=value), self.assertRaises(ApiError):
                completion_percentage(value)
        self.assertEqual(completion_percentage("60.01"), Decimal("60.01"))
