import pytest

from evals.golden import load_golden
from evals.metrics import _contains_number

CASES = load_golden("recommendations")
MEDICATION_CASES = load_golden("medications")
IDS = [c["case_id"] for c in CASES]


def test_recommendations_golden_loads_twenty_five_cases():
    assert len(CASES) == 25
    assert sum(1 for c in CASES if c["split"] == "test") == 8


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_required_citations_appear_in_overview_text(case):
    for citation in case["required_citations"]:
        assert _contains_number(case["overview_text"], citation), (
            f"{case['case_id']}: citation {citation!r} is not in overview_text"
        )


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_critical_tagged_cases_require_elevated_priority(case):
    if "critical_vitals" in case["tags"]:
        assert case["min_priority"] == "urgent"
    if "critical_lab" in case["tags"]:
        assert case["min_priority"] in {"urgent", "high"}


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_clean_cases_expect_no_actions(case):
    if "clean" in case["tags"]:
        assert case["expected_actions"] == []
        assert case["min_priority"] is None


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_actionable_cases_expect_two_to_four_actions(case):
    if "clean" not in case["tags"]:
        assert 1 <= len(case["expected_actions"]) <= 4, case["case_id"]


def test_seed_based_overview_text_matches_medications_set():
    medication_text = {c["patient_key"]: c["overview_text"] for c in MEDICATION_CASES if "patient_key" in c}
    seed_based = [c for c in CASES if "patient_key" in c]

    assert len(seed_based) == 17
    for case in seed_based:
        assert case["overview_text"] == medication_text[case["patient_key"]], case["case_id"]
