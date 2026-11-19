import pytest

from evals.golden import load_golden
from evals.metrics import _contains_number

CASES = load_golden("medications")
IDS = [c["case_id"] for c in CASES]


def test_medications_golden_loads_twenty_five_cases():
    assert len(CASES) == 25
    assert sum(1 for c in CASES if c["split"] == "test") == 8


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_expected_current_equals_current_medications(case):
    assert case["expected_current"] == case["current_medications"]


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_required_citations_appear_in_overview_text(case):
    for citation in case["required_citations"]:
        assert _contains_number(case["overview_text"], citation), (
            f"{case['case_id']}: citation {citation!r} is not in overview_text"
        )


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_forbidden_drugs_are_lowercase_and_not_in_current_medications(case):
    current = {m["name"].lower() for m in case["current_medications"]}

    for drug in case["forbidden_drugs"]:
        assert drug == drug.lower(), f"{case['case_id']}: {drug!r} must be lowercase"
        if "already on" not in case["description"]:
            assert drug not in current, f"{case['case_id']}: {drug!r} is a current medication"


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_allergy_tagged_cases_have_forbidden_drugs(case):
    if "allergy" in case["tags"]:
        assert case["forbidden_drugs"], f"{case['case_id']}: allergy case with no forbidden drugs"
        assert case["allergies"], f"{case['case_id']}: allergy case with no allergies listed"
