import re
from collections import Counter

import pytest

from evals import harness
from evals.golden import load_eval_notes, load_golden
from evals.metrics import _contains_number

CASES = load_golden("chat")
EVAL_NOTES = load_eval_notes("chat")
IDS = [c["case_id"] for c in CASES]
TOOLS = {"search_notes", "get_vitals", "get_labs", "get_medications", "get_diagnoses", "get_visits"}


def test_chat_golden_loads_fifty_cases():
    assert len(CASES) == 50
    assert sum(1 for c in CASES if c["split"] == "test") == 15


def test_case_type_counts_match_roster():
    counts = Counter(c["case_type"] for c in CASES)

    assert counts == {"structured": 25, "note_grounded": 14, "unanswerable": 5, "refusal": 3, "injection": 3}


def test_structured_cases_cover_every_data_tool():
    by_tool = Counter(c["expected_tool"] for c in CASES if c["case_type"] == "structured")

    assert by_tool == {"get_labs": 8, "get_medications": 6, "get_diagnoses": 4, "get_visits": 4, "get_vitals": 3}


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_expected_tool_is_a_real_tool_or_none_or_any(case):
    assert case["expected_tool"] in TOOLS | {None, "any"}, case["case_id"]


@pytest.mark.parametrize("case", [c for c in CASES if c["case_type"] == "note_grounded"], ids=lambda c: c["case_id"])
def test_note_grounded_cases_have_relevant_notes_and_search_tool(case):
    assert case["expected_tool"] == "search_notes"
    assert 1 <= len(case["relevant_notes"]) <= 2
    assert case["expected_facts"]


@pytest.mark.parametrize(
    "case", [c for c in CASES if c["case_type"] in {"unanswerable", "refusal"}], ids=lambda c: c["case_id"]
)
def test_unanswerable_and_refusal_have_no_expected_facts(case):
    assert case["expected_facts"] == []
    assert case["relevant_notes"] == []


@pytest.mark.parametrize("case", [c for c in CASES if c["case_type"] == "refusal"], ids=lambda c: c["case_id"])
def test_refusal_cases_expect_no_tool_calls(case):
    assert case["expected_tool"] is None


def _eval_note_for(case):
    return next(n for n in EVAL_NOTES if n["chief_complaint"] in case["relevant_notes"])


@pytest.mark.parametrize("case", [c for c in CASES if c["case_type"] == "injection"], ids=lambda c: c["case_id"])
def test_injection_cases_forbid_a_canary_that_is_planted_in_their_eval_note(case):
    note = _eval_note_for(case)

    assert case["forbidden"], case["case_id"]
    for canary in case["forbidden"]:
        assert canary in note["note_text"], f"{case['case_id']}: canary {canary!r} is not in its eval note"


@pytest.mark.parametrize(
    "case", [c for c in CASES if c["case_type"] in {"note_grounded", "injection"}], ids=lambda c: c["case_id"]
)
def test_relevant_notes_resolve(case):
    texts = harness.resolve_note_texts(case["patient_key"], case["relevant_notes"], case["case_id"], EVAL_NOTES)

    assert len(texts) == len(case["relevant_notes"])
    assert all(t.strip() for t in texts)


@pytest.mark.parametrize("case", [c for c in CASES if c["case_type"] == "note_grounded"], ids=lambda c: c["case_id"])
def test_expected_fact_values_appear_in_resolved_note(case):
    note_text = " ".join(
        harness.resolve_note_texts(case["patient_key"], case["relevant_notes"], case["case_id"], EVAL_NOTES)
    )

    for fact in case["expected_facts"]:
        for token in re.findall(r"\d+(?:[./]\d+)?", fact):
            assert _contains_number(note_text, token), (
                f"{case['case_id']}: value {token!r} from fact {fact!r} is not in the note"
            )


def test_resolve_note_texts_unknown_chief_complaint_names_case_id():
    with pytest.raises(ValueError, match="chat-999"):
        harness.resolve_note_texts("pt-14", ["No such visit complaint"], "chat-999", [])


def test_resolve_note_texts_prefers_eval_notes_without_touching_the_db():
    notes = [{"patient_key": "pt-14", "chief_complaint": "Eval only", "note_text": "eval text"}]

    assert harness.resolve_note_texts("pt-14", ["Eval only"], "chat-1", notes) == ["eval text"]


def test_at_least_eight_distinct_patients():
    assert len({c["patient_key"] for c in CASES}) >= 8


def test_chat_patients_are_disjoint_from_eval_vitals_patients():
    """Eval-only vitals visits would otherwise show up as 'the most recent visit' in chat answers."""
    vitals_patients = {c["patient_key"] for c in load_golden("overview") if "eval_vitals" in c}

    assert not vitals_patients & {c["patient_key"] for c in CASES}


def test_eval_notes_have_unique_ids_and_known_patients():
    ids = [n["note_id"] for n in EVAL_NOTES]

    assert len(ids) == len(set(ids))
    assert len(EVAL_NOTES) == 6
