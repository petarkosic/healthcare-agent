import re

import pytest

from evals.golden import load_golden
from evals.harness import build_case_source_text
from evals.metrics import _contains_number

pytestmark = pytest.mark.usefixtures("eval_data")  # creates the eval-only vitals rows the prompts depend on

CASES = load_golden("overview")
IDS = [c["case_id"] for c in CASES]


def test_overview_golden_loads_twenty_cases():
    assert len(CASES) == 20
    assert sum(1 for c in CASES if c["split"] == "test") == 6


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_critical_facts_are_subset_of_expected_facts(case):
    assert set(case["critical_facts"]) <= set(case["expected_facts"]), case["case_id"]


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_every_exact_value_in_gold_appears_in_source(case):
    """A gold fact the model was never given cannot be expected in its output."""
    source = build_case_source_text(case)

    for fact in case["expected_facts"]:
        for token in re.findall(r"\d+(?:[./]\d+)?", fact):
            assert _contains_number(source, token), (
                f"{case['case_id']}: value {token!r} from fact {fact!r} is not in the prompt"
            )


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_clean_cases_have_no_alerts_and_no_critical_facts(case):
    if "clean" in case["tags"]:
        assert case["expected_alerts"] == []
        assert case["critical_facts"] == []


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_eval_vitals_cases_are_tagged_critical_vitals(case):
    assert ("eval_vitals" in case) == ("critical_vitals" in case["tags"]), case["case_id"]


@pytest.mark.parametrize("case", [c for c in CASES if "eval_vitals" in c], ids=lambda c: c["case_id"])
def test_alert_expectations_follow_the_alert_floor(case):
    vitals = case["eval_vitals"]
    expect_pain_alert = vitals["pain_level"] >= 8
    expect_bp_alert = vitals["systolic"] >= 180

    alerts = " ".join(case["expected_alerts"]).lower()
    assert ("pain" in alerts) == expect_pain_alert, case["case_id"]
    assert ("blood pressure" in alerts) == expect_bp_alert, case["case_id"]
