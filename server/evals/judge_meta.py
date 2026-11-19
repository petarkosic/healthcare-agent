"""Meta-eval: measure the judges themselves against outputs with a known answer.

A judge that feeds a published number is only as trustworthy as its own catch rate,
false-alarm rate and agreement with human labels, so those get reported too.
"""
import json

from evals.golden import GOLDEN_DIR
from evals.judges.completeness import judge_completeness
from evals.judges.faithfulness import judge_faithfulness
from evals.scoring import Counts

LABEL_DIR = GOLDEN_DIR / "judge_labeled"


def _load(name: str) -> list[dict]:
    return json.loads((LABEL_DIR / name).read_text(encoding="utf-8"))["entries"]


def load_faithfulness_labels() -> list[dict]:
    return _load("faithfulness.json")


def load_completeness_labels() -> list[dict]:
    return _load("completeness.json")


def judge_meta_counts() -> dict[str, Counts]:
    """catch rate: planted fabrications the faithfulness judge flagged / planted.
    false alarm rate: clean outputs it flagged / clean outputs.
    agreement: findings where the completeness judge's status matches the label / findings."""
    caught = planted = alarms = clean = 0
    for entry in load_faithfulness_labels():
        flagged = not judge_faithfulness(source=entry["source"], output=entry["output_text"]).passed
        if entry["is_clean"]:
            clean += 1
            alarms += flagged
        else:
            planted += 1
            caught += flagged

    agree = total = 0
    for entry in load_completeness_labels():
        verdict = judge_completeness(output=entry["output_text"], required_findings=entry["required_findings"])
        statuses = [f.status for f in verdict.findings]
        for index, expected in enumerate(entry["expected_status"]):
            total += 1
            agree += index < len(statuses) and statuses[index] == expected

    return {
        "faithfulness_catch_rate": Counts(caught, planted),
        "faithfulness_false_alarm_rate": Counts(alarms, clean),
        "completeness_agreement": Counts(agree, total),
    }


def judge_meta_section() -> dict:
    """Same shape as scoring.aggregate() output, so the report treats it like a call."""
    return {
        "all": {
            name: {"num": counts.num, "den": counts.den, "score": counts.score}
            for name, counts in judge_meta_counts().items()
        },
        "by_split": {},
        "by_tag": {},
    }
