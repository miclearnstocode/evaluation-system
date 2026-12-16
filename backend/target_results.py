"""Compute released results from encrypted answers and the current cycle rules."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from random import SystemRandom
from typing import Any

from cryptography.exceptions import InvalidTag

if __package__:
    from .core import ApiError, _load_survey, fetch_all, fetch_one
    from .response_crypto import ascii_text, unseal
    from .scoring import (
        WeightedScore, _rounded, completed_performance_modules, counts_toward_module_score,
        module_totals, performance_components, performance_mean, performance_module_questions, rated_value, section_modules,
    )
else:
    from core import ApiError, _load_survey, fetch_all, fetch_one
    from response_crypto import ascii_text, unseal
    from scoring import (
        WeightedScore, _rounded, completed_performance_modules, counts_toward_module_score,
        module_totals, performance_components, performance_mean, performance_module_questions, rated_value, section_modules,
    )


def completion_percentage(value: Any) -> Decimal:
    try:
        percentage = Decimal(str(value))
        if percentage.is_finite() and 0 <= percentage <= 100 and percentage == _rounded(percentage):
            return percentage
    except (InvalidOperation, ValueError):
        pass
    raise ApiError("Minimum completion must be between 0 and 100 with at most two decimal places.")


def load_result_cycle(cursor, cycle_id):
    cycle = fetch_one(
        cursor,
        "SELECT id, title AS name, status, survey_id, min_completion_pct "
        "FROM eval_cycles WHERE id = %s",
        (cycle_id,),
    )
    if not cycle:
        raise ApiError("Cycle not found.", 404)
    if cycle["status"] not in {"open", "closed"}:
        raise ApiError("Results are available only for open or closed cycles.", 409)
    return cycle


@dataclass
class Response:
    answers: dict = field(default_factory=dict)
    score: WeightedScore = field(default_factory=WeightedScore)
    completed_modules: set[str] = field(default_factory=set)
    sections: dict = field(default_factory=lambda: defaultdict(WeightedScore))


def _output_score(value: Decimal | None) -> float | None:
    return float(_rounded(value)) if value is not None else None


def _section_scores(accumulators, sections):
    return [
        {"section_id": section["id"], "title": section["title"], "score": _output_score(accumulators[section["id"]].mean())}
        for section in sections
        if section["id"] in accumulators and accumulators[section["id"]].weight
    ]


def compute_target_results(
    cursor, cycle_id: int, target_id: int, *, cycle=None, survey=None,
    include_comments: bool = True, submission_link: str | None = None,
) -> dict:
    """Return scores from eligible answers without exposing evaluator identity."""
    if cycle is None:
        cycle = load_result_cycle(cursor, cycle_id)
    if survey is None:
        survey = _load_survey(cursor, cycle["survey_id"], include_scoring=True)
    threshold = completion_percentage(cycle["min_completion_pct"])
    sections = survey["sections"]
    modules = section_modules(sections)
    questions = {
        q["id"]: (q, section["id"])
        for section in sections
        for q in section["questions"]
        if q["type"] != "text" and not q.get("is_archived")
    }
    scope = (cycle_id, target_id)
    # The score table supplies response envelopes only, including empty submissions.
    # No cached scores or participation records determine completion or means.
    envelopes = fetch_all(
        cursor,
        "SELECT score_link_token AS submission_token FROM evaluator_response_scores "
        "WHERE cycle_id = %s AND target_id = %s",
        scope,
    )
    responses = defaultdict(Response, {
        ascii_text(row["submission_token"]): Response() for row in envelopes
    })
    result = {
        "status": "no_scored_questions",
        "weighted_mean": None,
        "section_scores": [],
        "module_scores": {},
        "module_contributions": {},
        "office_performance_percentage": None,
        "module_eligible_counts": {},
        "valid_count": 0,
        "excluded_count": len(responses),
        "min_completion_pct_used": float(threshold),
        "warnings": {"unreadable_answers": 0, "unreadable_comments": 0, "zero_weight_responses": 0},
        "questions": [],
        "individual_responses": [],
        "comments": [],
    }
    for row in fetch_all(
        cursor,
        "SELECT s.score_link_token AS submission_token, a.question_id, a.answer_payload FROM evaluator_answers a "
        "JOIN evaluator_response_scores s ON s.response_id = a.response_id "
        "WHERE s.cycle_id = %s AND s.target_id = %s",
        scope,
    ):
        response = responses[ascii_text(row["submission_token"])]
        question_id = row["question_id"]
        if question_id not in questions:
            continue
        try:
            answer = unseal("answer", row["answer_payload"])["value"]
        except (InvalidTag, ValueError, TypeError, AttributeError, KeyError):
            result["warnings"]["unreadable_answers"] += 1
            continue
        question, _ = questions[question_id]
        if (rated := rated_value(question, answer)) is not None:
            response.answers[question_id] = (answer, rated)

    if not questions:
        result["excluded_count"] = len(responses)
        return result

    indicators = performance_module_questions(questions, modules)
    valid = {}
    for token, response in responses.items():
        if indicators:
            response.completed_modules = completed_performance_modules(indicators, response.answers.keys(), threshold)
            if response.completed_modules:
                valid[token] = response
        elif len(response.answers) * 100 >= threshold * len(questions):
            # Retain survey-wide completion for legacy surveys without performance modules.
            valid[token] = response
    result["valid_count"] = len(valid)
    result["excluded_count"] = len(responses) - len(valid)
    aggregate = WeightedScore()
    section_totals = defaultdict(WeightedScore)
    distributions = defaultdict(Counter)
    eligible_by_module = Counter()
    for response in valid.values():
        for question_id, (_, (value, _)) in response.answers.items():
            question, section_id = questions[question_id]
            if not counts_toward_module_score(section_id, modules, response.completed_modules):
                continue
            weight = Decimal(str(question["score_weight"]))
            points = value * weight
            response.score.add(points, weight)
            response.sections[section_id].add(points, weight)
        if not response.score.weight:
            result["warnings"]["zero_weight_responses"] += 1
            continue
        aggregate.add(response.score.points, response.score.weight)
        for section_id, score in response.sections.items():
            section_totals[section_id].add(score.points, score.weight)
        eligible_by_module.update({
            modules[section_id]
            for section_id, score in response.sections.items()
            if section_id in modules and score.weight
        })
        for question_id, (answer, _) in response.answers.items():
            question, section_id = questions[question_id]
            if not counts_toward_module_score(section_id, modules, response.completed_modules):
                continue
            selections = answer if question["type"] == "multi_choice" else [int(answer)]
            distributions[question_id].update(selections)

    if not valid:
        result["status"] = "no_valid_responses"
        return result

    result["status"] = "released"
    totals_by_module = module_totals(section_totals, modules)
    result["module_scores"] = {
        module: _output_score(score.mean()) for module, score in totals_by_module.items()
    }
    result["module_eligible_counts"] = {module: eligible_by_module[module] for module in totals_by_module}
    result["weighted_mean"] = _output_score(performance_mean(totals_by_module, aggregate, modules))
    components = performance_components(totals_by_module)
    if components:
        # The evaluation modules use a five-point rating scale. Round only for display.
        percentage_points = Decimal(100) / Decimal(5)
        result["module_contributions"] = {
            module: {
                "percentage_points": _output_score(score * percentage_points),
                "max_points": _output_score(weight * 100),
            }
            for module, (score, weight) in components.items()
        }
        result["office_performance_percentage"] = _output_score(
            sum((score for score, _ in components.values()), Decimal(0)) * percentage_points
        )
    result["section_scores"] = _section_scores(section_totals, sections)
    display_questions = (
        (question, section["id"])
        for section in sections
        for question in section["questions"]
        if not question.get("is_archived")
    )
    for question, section_id in display_questions:
        counts = distributions.get(question["id"], {})
        labels = {option["id"]: option["label"] for option in question["options"]}
        if question["type"] == "yes_no":
            labels = {0: "No", 1: "Yes"}
        mean = None
        if counts and question["type"] in {"scale", "rating", "yes_no"}:
            points = sum(
                (rated_value(question, value)[0] * count for value, count in counts.items()),
                Decimal(0),
            )
            mean = float(_rounded(points / Decimal(sum(counts.values()))))
        result["questions"].append({
            "id": question["id"], "text": question["question_text"], "type": question["type"], "mean": mean,
            "module": modules.get(section_id),
            "distribution": [
                {"value": value, "label": labels.get(value, str(value)), "count": count}
                for value, count in sorted(counts.items())
            ],
        })

    for token, response in valid.items():
        if (submission_link is not None and token != submission_link) or not response.score.weight:
            continue
        result["individual_responses"].append({
            "mean_score": _output_score(performance_mean(
                module_totals(response.sections, modules), response.score, modules,
            )),
            "section_scores": _section_scores(response.sections, sections),
            "answers": [
                {
                    "question": question["question_text"],
                    "answer": response.answers[question_id][1][1],
                    "score": (
                        float(_rounded(response.answers[question_id][1][0] * Decimal(str(question["score_weight"]))))
                        if counts_toward_module_score(section_id, modules, response.completed_modules) else None
                    ),
                }
                for question_id, (question, section_id) in questions.items()
                if question_id in response.answers
            ],
        })

    if include_comments and valid:
        for row in fetch_all(
            cursor,
            "SELECT cm.id, cm.submission_token, cm.question_id, q.prompt AS question, cm.comment_text, cm.status "
            "FROM comments cm JOIN evaluator_response_scores s ON s.score_link_token = cm.submission_token "
            "JOIN questions q ON q.id = cm.question_id "
            "WHERE s.cycle_id = %s AND s.target_id = %s AND q.survey_id = %s AND q.is_archived = 0",
            (*scope, cycle["survey_id"]),
        ):
            token = ascii_text(row["submission_token"])
            if token not in valid or (submission_link is not None and token != submission_link):
                continue
            try:
                body = unseal("comment", row["comment_text"])
                if not isinstance(body, str):
                    raise ValueError
            except (InvalidTag, ValueError, TypeError, AttributeError):
                result["warnings"]["unreadable_comments"] += 1
                continue
            result["comments"].append({
                "id": row["id"], "question_id": row["question_id"], "question": row["question"],
                "body": body, "status": row["status"],
            })
    random = SystemRandom()
    random.shuffle(result["individual_responses"])
    random.shuffle(result["comments"])
    return result
