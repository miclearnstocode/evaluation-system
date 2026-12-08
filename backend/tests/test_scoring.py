import unittest
from decimal import Decimal

from backend.core import validate_questions
from backend.scoring import NOT_APPLICABLE, calculate_response_scores


class ResponseScoringTests(unittest.TestCase):
    def test_scores_answers_and_averages_dynamic_sections(self):
        sections = [
            {
                "id": 10,
                "title": "Service",
                "questions": [
                    {"id": 1, "type": "scale", "score_weight": 2.5},
                    {"id": 2, "type": "yes_no", "score_weight": 3},
                    {
                        "id": 3,
                        "type": "single_choice",
                        "options": [{"id": 31, "label": "First", "points": 2.25}],
                    },
                    {
                        "id": 4,
                        "type": "multi_choice",
                        "options": [{"id": 41, "label": "A", "points": 1.5}, {"id": 42, "label": "B", "points": 3}],
                    },
                    {"id": 5, "type": "text"},
                ],
            },
            {"id": 20, "title": "Support", "questions": [{"id": 6, "type": "rating", "score_weight": 1}]},
        ]

        result = calculate_response_scores(
            sections,
            [(1, 4), (2, 1), (3, 31), (4, [41, 42]), (5, "Helpful"), (6, 1)],
        )

        self.assertEqual(result["section_scores"][0]["score"], Decimal("2.63"))
        self.assertEqual(result["section_scores"][1]["score"], Decimal("1.00"))
        self.assertEqual(result["total_score"], Decimal("20.75"))
        self.assertEqual(result["mean_score"], Decimal("2.44"))
        self.assertIsNone(result["question_scores"][5])
        self.assertEqual(result["question_scores"][4], Decimal("4.50"))

    def test_not_applicable_is_saved_but_excluded_from_scores(self):
        sections = [
            {"id": 1, "title": "Service Performance", "questions": [
                {"id": 1, "type": "scale", "required": True},
                {"id": 2, "type": "rating", "required": True},
            ]},
            {"id": 2, "title": "Management", "questions": [
                {"id": 3, "type": "rating", "required": True},
            ]},
        ]
        questions = [question for section in sections for question in section["questions"]]
        tallies, _, answers = validate_questions(
            questions, {"1": 4, "2": NOT_APPLICABLE, "3": NOT_APPLICABLE},
        )
        self.assertEqual(tallies, [(1, 4)])
        self.assertEqual(answers, [(1, 4), (2, NOT_APPLICABLE), (3, NOT_APPLICABLE)])

        result = calculate_response_scores(sections, answers, Decimal("50"))
        self.assertEqual(result["question_scores"], {1: Decimal("4.00"), 2: None, 3: None})
        self.assertEqual(result["section_scores"], [{"section_id": 1, "title": "Service Performance", "score": Decimal("4.00")}])
        self.assertEqual(result["total_score"], Decimal("4.00"))
        self.assertEqual(result["mean_score"], Decimal("4.00"))

        all_not_applicable = calculate_response_scores(sections, [
            (1, NOT_APPLICABLE), (2, NOT_APPLICABLE), (3, NOT_APPLICABLE),
        ])
        self.assertEqual(all_not_applicable["section_scores"], [])
        self.assertEqual(all_not_applicable["section_count"], 0)
        self.assertIsNone(all_not_applicable["total_score"])
        self.assertIsNone(all_not_applicable["mean_score"])

    def test_private_receipt_uses_the_same_module_weights(self):
        sections = [
            {"id": i, "title": f"Module {module}", "questions": [{"id": i, "type": "scale"}]}
            for i, module in enumerate("ABCD", start=1)
        ]
        result = calculate_response_scores(sections, [(1, 4), (2, 2), (3, 5), (4, 1)])
        self.assertEqual(result["mean_score"], Decimal("3.70"))
        self.assertEqual(result["section_scores"][-1]["score"], Decimal("1.00"))
        partial = calculate_response_scores(sections, [(1, 4), (2, 2), (3, NOT_APPLICABLE), (4, 5)])
        self.assertEqual(partial["mean_score"], Decimal("3.14"))
        self.assertIsNone(calculate_response_scores(sections, [(4, 5)])["mean_score"])

    def test_private_receipt_drops_only_modules_below_the_threshold(self):
        sections = [
            {
                "id": section_id, "title": f"Module {module}",
                "questions": [{"id": q, "type": "scale"} for q in range(first, first + 5)],
            }
            for section_id, module, first in [(1, "A", 1), (2, "B", 6), (3, "C", 11)]
        ]
        answers = [(1, 5), (2, 5), (3, NOT_APPLICABLE), (6, 1), (7, 1), (8, 1), (11, 5), (12, 5), (13, 5)]
        result = calculate_response_scores(sections, answers)
        self.assertIsNone(result["question_scores"][1])
        self.assertEqual([section["section_id"] for section in result["section_scores"]], [2, 3])
        self.assertEqual(result["mean_score"], Decimal("3.00"))
        self.assertEqual(calculate_response_scores(sections, answers, Decimal("40"))["mean_score"], Decimal("3.80"))

    def test_unanswered_and_empty_sections_have_no_score(self):
        result = calculate_response_scores(
            [
                {"id": 1, "title": "Answered", "questions": [{"id": 1, "type": "yes_no"}]},
                {"id": 2, "title": "Empty", "questions": []},
            ],
            [],
        )

        self.assertEqual(result["section_count"], 0)
        self.assertIsNone(result["total_score"])
        self.assertIsNone(result["mean_score"])


if __name__ == "__main__":
    unittest.main()
