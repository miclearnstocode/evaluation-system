from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Any


NOT_APPLICABLE = "N/A"
DEFAULT_MIN_COMPLETION_PCT = Decimal("60.00")
PERFORMANCE_WEIGHTS = {"A": Decimal("0.40"), "B": Decimal("0.30"), "C": Decimal("0.30")}
_CENT = Decimal("0.01")


def _rounded(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


@dataclass
class WeightedScore:
    points: Decimal = Decimal(0)
    weight: Decimal = Decimal(0)

    def add(self, points: Decimal, weight: Decimal):
        self.points += points
        self.weight += weight

    def mean(self) -> Decimal | None:
        return self.points / self.weight if self.weight else None


# The same section titles and explicit module prefixes used by the evaluation form.
_MODULE_SECTION_PATTERNS = {
    "D": r"overall satisfaction|qualitative feedback|additional comments|^comments$|^feedback$",
    "C": r"management|accountability",
    "B": r"leadership",
    "A": r"service performance|responsiveness|professionalism|communication|quality of service",
}


def section_modules(sections):
    modules = {}
    for section in sections:
        title = section["title"].strip().lower()
        explicit = re.match(r"^module\s+([a-d])\b", title)
        module = explicit[1].upper() if explicit else next(
            (key for key, pattern in _MODULE_SECTION_PATTERNS.items() if re.search(pattern, title)),
            None,
        )
        if module is not None:
            modules[section["id"]] = module
    return modules


def performance_module_questions(questions, modules):
    indicators = {}
    for question_id, (_, section_id) in questions.items():
        module = modules.get(section_id)
        if module in PERFORMANCE_WEIGHTS:
            indicators.setdefault(module, set()).add(question_id)
    return indicators


def completed_performance_modules(indicators, rated_ids, threshold):
    return {
        module for module, question_ids in indicators.items()
        if len(question_ids.intersection(rated_ids)) * 100 >= threshold * len(question_ids)
    }


def counts_toward_module_score(section_id, modules, completed):
    module = modules.get(section_id)
    return module not in PERFORMANCE_WEIGHTS or module in completed


def module_totals(section_totals, modules):
    totals = {module: WeightedScore() for module in "ABCD"}
    for section_id, score in section_totals.items():
        module = modules.get(section_id)
        if module is not None:
            totals[module].add(score.points, score.weight)
    return totals


def performance_components(totals):
    # Redistribute weight across A–C modules with qualifying ratings.
    # Module D never enters the performance calculation.
    means = {
        module: (mean, weight)
        for module, weight in PERFORMANCE_WEIGHTS.items()
        if (mean := totals[module].mean()) is not None
    }
    available_weight = sum((weight for _, weight in means.values()), Decimal(0))
    return {
        module: (mean * weight / available_weight, weight / available_weight)
        for module, (mean, weight) in means.items()
    }


def performance_mean(totals, all_scores: WeightedScore, modules) -> Decimal | None:
    if not modules:
        return all_scores.mean()
    components = performance_components(totals)
    return sum((score for score, _ in components.values()), Decimal(0)) if components else None


def rated_value(question, answer):
    """Return the unweighted points and display value for a typed, rated answer."""
    kind = question["type"]
    if kind in {"scale", "rating"}:
        minimum = question.get("scale_min")
        maximum = question.get("scale_max")
        if type(answer) is int and (1 if minimum is None else minimum) <= answer <= (5 if maximum is None else maximum):
            return Decimal(answer), answer
        return None
    options = question.get("options", [])
    if kind == "yes_no":
        if type(answer) not in (int, bool) or answer not in (0, 1):
            return None
        label = "Yes" if answer else "No"
        # Older yes/no items have no option rows and store 0/1.
        if not options:
            return Decimal(int(answer)), label
        names = {label.lower(), str(bool(answer)).lower()}
        option = next((o for o in options if str(o["option_key"]).lower() in names or o["label"].lower() in names), None)
        if option is None:
            option = next((o for o in options if o["option_key"] == str(int(answer))), None)
        return (Decimal(str(option["points"])), label) if option else None
    options_by_id = {option["id"]: option for option in options}
    if kind == "single_choice" and type(answer) is int and answer in options_by_id:
        option = options_by_id[answer]
        return Decimal(str(option["points"])), option["label"]
    if kind == "multi_choice" and isinstance(answer, list) and answer:
        if all(type(option_id) is int and option_id in options_by_id for option_id in answer) and len(set(answer)) == len(answer):
            selected = [options_by_id[option_id] for option_id in answer]
            return sum((Decimal(str(o["points"])) for o in selected), Decimal(0)), [o["label"] for o in selected]
    return None


def calculate_response_scores(
    sections: list[dict[str, Any]],
    individual_answers: list[tuple[int, Any]],
    min_completion_pct: Decimal = DEFAULT_MIN_COMPLETION_PCT,
) -> dict[str, Any]:
    """Score a private submission receipt without applying a cohort release gate."""
    answers_by_question = dict(individual_answers)
    question_scores: dict[int, Decimal | None] = dict.fromkeys(answers_by_question)
    section_scores = []
    all_scores = WeightedScore()
    totals_by_section = {}
    modules = section_modules(sections)
    questions = {
        question["id"]: (question, section["id"])
        for section in sections
        for question in section["questions"]
        if question["type"] != "text" and not question.get("is_archived")
    }
    rated = {
        question_id: value
        for question_id, (question, _) in questions.items()
        if (value := rated_value(question, answers_by_question.get(question_id))) is not None
    }
    indicators = performance_module_questions(questions, modules)
    completed = completed_performance_modules(indicators, rated.keys(), Decimal(str(min_completion_pct)))

    for question_id, (value, _) in rated.items():
        question, section_id = questions[question_id]
        if not counts_toward_module_score(section_id, modules, completed):
            continue
        weight = Decimal(str(question.get("score_weight", 1)))
        points = value * weight
        question_scores[question_id] = _rounded(points)
        totals_by_section.setdefault(section_id, WeightedScore()).add(points, weight)
        all_scores.add(points, weight)

    for section in sections:
        score = totals_by_section.get(section["id"])
        if score is not None and score.weight:
            section_scores.append({
                "section_id": section["id"],
                "title": section["title"],
                "score": _rounded(score.mean()),
            })

    totals_by_module = module_totals(totals_by_section, modules)
    mean = performance_mean(totals_by_module, all_scores, modules)
    return {
        "question_scores": question_scores,
        "section_scores": section_scores,
        "total_score": _rounded(all_scores.points) if all_scores.weight else None,
        "mean_score": _rounded(mean) if mean is not None else None,
        "section_count": len(section_scores),
    }
