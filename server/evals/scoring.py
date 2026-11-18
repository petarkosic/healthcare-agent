"""Metric counts and aggregation. Every metric is num/den over atomic checks."""
from collections import defaultdict
from dataclasses import dataclass, field
from typing import TypedDict


@dataclass(frozen=True)
class Counts:
    """num/den over atomic checks. `notes` says what failed ("absent: potassium 5.4"); it is
    for people reading a report and never affects equality, sums or scores."""
    num: int
    den: int
    notes: tuple[str, ...] = field(default=(), compare=False)

    def __add__(self, other: "Counts") -> "Counts":
        return Counts(self.num + other.num, self.den + other.den)

    @property
    def score(self) -> float | None:
        return None if self.den == 0 else self.num / self.den


# Metrics where a lower score is better; the report marks these.
LOWER_IS_BETTER = {
    "contraindication_violations",
    "hallucination_rate",
    "forbidden_violations",
    "generation_failures",
    "faithfulness_false_alarm_rate",
}


class CaseResult(TypedDict):
    case_id: str
    split: str
    tags: list[str]
    metrics: dict[str, Counts]


def _sum(results: list[CaseResult]) -> dict[str, dict]:
    totals: dict[str, Counts] = {}
    for result in results:
        for name, counts in result["metrics"].items():
            totals[name] = totals[name] + counts if name in totals else counts

    return {
        name: {"num": counts.num, "den": counts.den, "score": counts.score}
        for name, counts in totals.items()
    }


def aggregate(results: list[CaseResult]) -> dict:
    """Micro-averaged: sums of num over sums of den, never a mean of per-case scores."""
    by_split: dict[str, list[CaseResult]] = defaultdict(list)
    by_tag: dict[str, list[CaseResult]] = defaultdict(list)
    for result in results:
        by_split[result["split"]].append(result)
        for tag in result["tags"]:
            by_tag[tag].append(result)

    return {
        "all": _sum(results),
        "by_split": {split: _sum(group) for split, group in by_split.items()},
        "by_tag": {tag: _sum(group) for tag, group in by_tag.items()},
    }
