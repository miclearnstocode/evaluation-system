import unittest

from backend.comment_analysis import analyze_comments


class CommentAnalysisTests(unittest.TestCase):
    def test_analysis_returns_aggregate_sentiment_and_local_themes(self):
        comments = [
            "The staff were helpful and service was quick.",
            "Helpful staff gave quick service.",
            "The process was confusing and the service was slow.",
            "The slow process needs improvement.",
        ]
        labels = ["Positive", "Very Positive", "Negative", "Negative"]

        def classifier(texts, **kwargs):
            self.assertEqual(texts, comments)
            self.assertTrue(kwargs["truncation"])
            return [{"label": label} for label in labels]

        result = analyze_comments(comments, classifier=classifier)

        self.assertEqual(result["comment_count"], 4)
        self.assertEqual(
            {item["label"]: item["count"] for item in result["sentiment"]},
            {
                "Very Negative": 0,
                "Negative": 2,
                "Neutral": 0,
                "Positive": 1,
                "Very Positive": 1,
            },
        )
        self.assertTrue(result["themes"])
        self.assertEqual(sum(theme["comment_count"] for theme in result["themes"]), len(comments))

    def test_empty_comments_skip_model_loading(self):
        def classifier(*args, **kwargs):
            self.fail("The classifier should not run when there are no comments.")

        result = analyze_comments([" ", ""], classifier=classifier)

        self.assertEqual(result["comment_count"], 0)
        self.assertEqual(result["themes"], [])
        self.assertTrue(all(item["count"] == 0 for item in result["sentiment"]))

    def test_comments_with_only_stop_words_have_no_extracted_topics(self):
        result = analyze_comments(
            ["the and that", "ang at ay"],
            classifier=lambda texts, **kwargs: [{"label": "Neutral"} for _ in texts],
        )

        self.assertEqual(result["comment_count"], 2)
        self.assertEqual(result["themes"], [])


if __name__ == "__main__":
    unittest.main()
