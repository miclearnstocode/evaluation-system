import unittest

from backend.app import ApiError, validate_questions, validate_survey_payload


class SubmissionValidationTests(unittest.TestCase):
    def setUp(self):
        self.questions = [
            {"id": 1, "type": "scale", "required": True, "scale_min": 1, "scale_max": 5, "options": []},
            {"id": 2, "type": "single_choice", "required": True, "options": [{"id": 21}, {"id": 22}]},
            {"id": 3, "type": "multi_choice", "required": False, "options": [{"id": 31}, {"id": 32}]},
            {"id": 4, "type": "yes_no", "required": True, "options": []},
            {"id": 5, "type": "text", "required": False, "options": []},
        ]

    def test_valid_answers_become_aggregate_values_and_standalone_comments(self):
        tallies, comments, individual_answers = validate_questions(
            self.questions,
            {"1": 4, "2": 21, "3": [31, 32], "4": True, "5": "  Nice service, we're happy.  "},
        )
        self.assertEqual(tallies, [(1, 4), (2, 21), (3, 31), (3, 32), (4, 1)])
        self.assertEqual(comments, [(5, "Nice service, we're happy.")])
        self.assertEqual(
            individual_answers,
            [(1, 4), (2, 21), (3, [31, 32]), (4, 1), (5, "Nice service, we're happy.")],
        )

    def test_text_comments_reject_markup_code_and_sql_syntax(self):
        for comment in (
            "<script>alert(1)</script>",
            "print('hello')",
            "DROP TABLE comments;--",
            "const result = true;",
        ):
            with self.subTest(comment=comment), self.assertRaises(ApiError):
                validate_questions(self.questions, {"5": comment})

    def test_text_comments_accept_local_dialects(self):
        for comment in ("Maayo gid ang pagbulig. Salamat!", "Daghang salamat sa inyong tabang.", "Salamat po sa tulong."):
            with self.subTest(comment=comment):
                _, comments, _ = validate_questions(self.questions, {"1": 4, "2": 21, "4": True, "5": comment})
                self.assertEqual(comments, [(5, comment)])

    def test_text_comments_reject_unsupported_symbols_and_controls(self):
        for comment in ("こんにちは", "Salámat", "hello & goodbye", "hello\tworld"):
            with self.subTest(comment=comment), self.assertRaises(ApiError):
                validate_questions(self.questions, {"1": 4, "2": 21, "4": True, "5": comment})

    def test_rejects_unknown_question_and_invalid_options(self):
        with self.assertRaises(ApiError):
            validate_questions(self.questions, {"1": 3, "2": 999, "4": False})
        with self.assertRaises(ApiError):
            validate_questions(self.questions, {"1": 3, "2": 21, "3": [31, 31], "4": False})

    def test_rejects_missing_required_and_out_of_range_answers(self):
        with self.assertRaises(ApiError):
            validate_questions(self.questions, {"1": 3, "2": 21})
        with self.assertRaises(ApiError):
            validate_questions(self.questions, {"1": 6, "2": 21, "4": False})

    def test_survey_rejects_identifying_questions(self):
        with self.assertRaises(ApiError):
            validate_survey_payload(
                [{"title": "About you", "questions": [{"type": "text", "text": "What is your email address?"}]}]
            )

    def test_survey_validates_choice_options_and_accepts_safe_content(self):
        sections = validate_survey_payload(
            [
                {
                    "title": "Service",
                    "questions": [
                        {"type": "scale", "text": "How satisfied are you?", "required": True},
                        {"type": "single_choice", "text": "Which service did you use?", "options": ["Library", "Registrar"]},
                    ],
                }
            ]
        )
        self.assertEqual(len(sections[0]["questions"]), 2)
        self.assertEqual(sections[0]["questions"][0]["score_weight"], 1)
        self.assertEqual(sections[0]["questions"][1]["options"][0]["points"], 1)
        weighted = validate_survey_payload(
            [
                {
                    "title": "Weighted",
                    "questions": [
                        {
                            "type": "multi_choice",
                            "text": "Which services did you use?",
                            "score_weight": 2.5,
                            "options": [
                                {"label": "Library", "points": 1.25},
                                {"label": "Registrar", "points": 3},
                            ],
                        }
                    ],
                }
            ]
        )
        self.assertEqual(weighted[0]["questions"][0]["score_weight"], 2.5)
        self.assertEqual(weighted[0]["questions"][0]["options"][0]["points"], 1.25)
        with self.assertRaises(ApiError):
            validate_survey_payload(
                [{"title": "Service", "questions": [{"type": "single_choice", "text": "Choose one", "options": ["Same", "Same"]}]}]
            )
        with self.assertRaises(ApiError):
            validate_survey_payload(
                [
                    {
                        "title": "Weighted",
                        "questions": [
                            {
                                "type": "single_choice",
                                "text": "Choose one",
                                "options": [{"label": "Option", "points": -1}],
                            }
                        ],
                    }
                ]
            )

    def test_survey_normalizes_optional_question_translation(self):
        sections = validate_survey_payload(
            [
                {
                    "title": "Service",
                    "translation": "  Serbisyo  ",
                    "questions": [
                        {
                            "type": "scale",
                            "text": "The Head of Office treats me with courtesy.",
                            "translation": "  Ginatrato ako sang puno sang opisina nga may pagtahod.  ",
                        },
                        {
                            "type": "scale",
                            "text": "Question without translation",
                            "translation": "   ",
                        },
                    ],
                },
                {
                    "title": "Leadership",
                    "translation": "   ",
                    "questions": [{"type": "scale", "text": "Plain question"}],
                },
            ]
        )
        self.assertEqual(sections[0]["translation"], "Serbisyo")
        self.assertIsNone(sections[1]["translation"])
        self.assertEqual(
            sections[0]["questions"][0]["translation"],
            "Ginatrato ako sang puno sang opisina nga may pagtahod.",
        )
        self.assertIsNone(sections[0]["questions"][1]["translation"])
        with self.assertRaises(ApiError):
            validate_survey_payload(
                [
                    {
                        "title": "Service",
                        "translation": "x" * 1001,
                        "questions": [{"type": "scale", "text": "Ok"}],
                    }
                ]
            )
        with self.assertRaises(ApiError):
            validate_survey_payload(
                [
                    {
                        "title": "Service",
                        "questions": [
                            {
                                "type": "scale",
                                "text": "Too long",
                                "translation": "x" * 1001,
                            }
                        ],
                    }
                ]
            )


if __name__ == "__main__":
    unittest.main()
