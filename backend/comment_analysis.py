"""Local sentiment and topic analysis for approved evaluation comments."""

from __future__ import annotations

from collections import Counter
from functools import lru_cache
from math import isqrt
from typing import Any, Callable

MODEL_ID = "tabularisai/multilingual-sentiment-analysis"
MODEL_REVISION = "eea032081f8d247b4303ef3565e7cec1b6f201c9"
SENTIMENT_LABELS = (
    "Very Negative",
    "Negative",
    "Neutral",
    "Positive",
    "Very Positive",
)

TAGALOG_STOP_WORDS = {
    "ang", "at", "ay", "dahil", "din", "ito", "iyon", "kami", "kanila",
    "kayo", "ko", "kung", "mga", "na", "ng", "ni", "nito", "natin",
    "nila", "namin", "para", "pero", "po", "sa", "si", "sila", "tayo",
    "the", "with", "this", "that", "there", "their", "they", "them",
    "have", "has", "had", "was", "were", "are", "and", "for", "from",
    "not", "but", "our", "you", "your", "very", "more", "also",
}


class CommentAnalysisUnavailable(RuntimeError):
    """Raised when the local sentiment model cannot be loaded."""


@lru_cache(maxsize=1)
def _load_sentiment_classifier() -> Callable[..., list[dict[str, Any]]]:
    try:
        from transformers import pipeline  # pyright: ignore[reportMissingImports]
    except ImportError as error:
        raise CommentAnalysisUnavailable(
            "Comment analysis dependencies are missing. Install backend requirements and try again."
        ) from error

    try:
        return pipeline(
            "text-classification",
            model=MODEL_ID,
            revision=MODEL_REVISION,
            device=-1,
        )
    except (ImportError, OSError) as error:
        raise CommentAnalysisUnavailable(
            "The local sentiment model could not be loaded. Check model-cache access and backend connectivity."
        ) from error


def _sentiment_summary(texts: list[str], classifier: Callable[..., Any]) -> list[dict[str, Any]]:
    predictions = classifier(texts, truncation=True, max_length=512, batch_size=16)
    if len(predictions) != len(texts):
        raise RuntimeError("The sentiment model returned an unexpected number of predictions.")

    counts = Counter({label: 0 for label in SENTIMENT_LABELS})
    for prediction in predictions:
        label = str(prediction["label"]).strip().casefold()
        if label.startswith("label_"):
            try:
                label = SENTIMENT_LABELS[int(label.removeprefix("label_"))].casefold()
            except (ValueError, IndexError):
                raise RuntimeError("The sentiment model returned an unknown label.") from None
        matching_label = next((item for item in SENTIMENT_LABELS if item.casefold() == label), None)
        if matching_label is None:
            raise RuntimeError("The sentiment model returned an unknown label.")
        counts[matching_label] += 1

    total = len(texts)
    return [
        {
            "label": label,
            "count": counts[label],
            "percentage": round(counts[label] * 100 / total, 1),
        }
        for label in SENTIMENT_LABELS
    ]


def _extract_themes(texts: list[str]) -> list[dict[str, Any]]:
    from sklearn.decomposition import NMF  # pyright: ignore[reportMissingImports, reportMissingModuleSource]
    from sklearn.feature_extraction.text import TfidfVectorizer  # pyright: ignore[reportMissingImports, reportMissingModuleSource]

    vectorizer = TfidfVectorizer(
        stop_words=sorted(TAGALOG_STOP_WORDS),
        ngram_range=(1, 2),
        max_features=1000,
        token_pattern=r"(?u)\b[\w'-]{3,}\b",
    )
    if not any(vectorizer.build_analyzer()(text) for text in texts):
        return []
    matrix = vectorizer.fit_transform(texts)
    if not matrix.shape[1]:
        return []

    topic_count = min(5, max(1, isqrt(len(texts))), matrix.shape[0], matrix.shape[1])
    model = NMF(n_components=topic_count, init="nndsvda", random_state=0, max_iter=300)
    document_topics = model.fit_transform(matrix)
    terms = vectorizer.get_feature_names_out()
    themes = []
    for topic_index, weights in enumerate(model.components_):
        top_indices = weights.argsort()[::-1][:5]
        keywords = [str(terms[index]) for index in top_indices if weights[index] > 0]
        if not keywords:
            continue
        comments_in_topic = sum(
            int(document_topics[index].argmax() == topic_index)
            for index in range(len(texts))
        )
        themes.append({
            "name": ", ".join(keywords[:3]),
            "keywords": keywords,
            "comment_count": comments_in_topic,
        })
    return sorted(themes, key=lambda theme: theme["comment_count"], reverse=True)


def analyze_comments(
    comments: list[str],
    *,
    classifier: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Analyze comments in memory and return aggregate sentiment and topic results."""
    texts = [comment.strip() for comment in comments if comment.strip()]
    if not texts:
        return {
            "comment_count": 0,
            "sentiment": [
                {"label": label, "count": 0, "percentage": 0.0}
                for label in SENTIMENT_LABELS
            ],
            "themes": [],
        }

    sentiment_classifier = classifier or _load_sentiment_classifier()
    return {
        "comment_count": len(texts),
        "sentiment": _sentiment_summary(texts, sentiment_classifier),
        "themes": _extract_themes(texts),
    }


def warm_model() -> None:
    """Download and initialize the pinned local model before serving analysis."""
    _load_sentiment_classifier()


if __name__ == "__main__":
    warm_model()
