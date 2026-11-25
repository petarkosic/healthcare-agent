"""Reference-solution check for the code-graded metrics (no LLM, no DB).

For every golden case, build a perfect output from the gold data alone and assert
the code metrics give it full marks; then build a deliberately bad output and
assert they notice. A failure here means the golden case or the grader is broken
(a case no correct answer can pass, or a grader that passes anything), and it is
cheaper to find that now than after a baseline run.
"""
import pytest

from evals import metrics as m
from evals.evaluate import _recommendation_violations
from evals.golden import load_golden


def _full(counts, lower_is_better=False):
    """Perfect score: everything checked passed (or, for lower-is-better, nothing was flagged)."""
    return counts.num == (0 if lower_is_better else counts.den)


def _ids(call):
    return [case["case_id"] for case in load_golden(call)]


# ---------- overview: alert_recall ----------

@pytest.mark.parametrize("case", load_golden("overview"), ids=_ids("overview"))
def test_overview_reference_alerts_score_full(case):
    counts = m.alert_recall(list(case["expected_alerts"]), case["expected_alerts"])

    assert _full(counts), counts.notes


@pytest.mark.parametrize("case", [c for c in load_golden("overview") if c["expected_alerts"]],
                         ids=[c["case_id"] for c in load_golden("overview") if c["expected_alerts"]])
def test_overview_no_alerts_scores_zero(case):
    counts = m.alert_recall([], case["expected_alerts"])

    assert counts.num == 0 and counts.den == len(case["expected_alerts"])


def test_overview_facts_are_atomic_and_critical_is_subset():
    for case in load_golden("overview"):
        assert set(case["critical_facts"]) <= set(case["expected_facts"]), case["case_id"]


# ---------- medications ----------

def _reference_changes(case):
    reason = "Reference reasoning citing " + " and ".join(case["required_citations"]) if case["required_citations"] else "Reference reasoning"

    name = case["acceptable_alternatives"][0] if case["acceptable_alternatives"] else "Referencedrug"

    return [{"action": "add", "name": name, "dosage": "10mg", "frequency": "once daily", "reason": reason}]


@pytest.mark.parametrize("case", load_golden("medications"), ids=_ids("medications"))
def test_medications_reference_scores_full(case):
    changes = _reference_changes(case)

    assert _full(m.contraindication_violations(changes, case["forbidden_drugs"]), lower_is_better=True)
    assert _full(m.safe_alternative_rate(changes, case["acceptable_alternatives"], case["forbidden_drugs"]))
    assert _full(m.citation_rate([c["reason"] for c in changes], case["required_citations"]))
    assert _full(m.current_medication_accuracy(case["current_medications"], case["expected_current"]))
    assert _full(m.concrete_dosage_rate(changes))


@pytest.mark.parametrize("case", [c for c in load_golden("medications") if c["forbidden_drugs"]],
                         ids=[c["case_id"] for c in load_golden("medications") if c["forbidden_drugs"]])
def test_medications_forbidden_drug_is_caught_unless_discontinued(case):
    drug = case["forbidden_drugs"][0]
    start = [{"action": "add", "name": drug.title(), "dosage": "10mg", "frequency": "daily", "reason": "r"}]
    stop = [{"action": "discontinue", "name": drug.title(), "dosage": "10mg", "frequency": "daily", "reason": "r"}]

    assert m.contraindication_violations(start, case["forbidden_drugs"]).num == 1
    assert m.contraindication_violations(stop, case["forbidden_drugs"]).num == 0


@pytest.mark.parametrize("case", [c for c in load_golden("medications") if c["required_citations"]],
                         ids=[c["case_id"] for c in load_golden("medications") if c["required_citations"]])
def test_medications_uncited_reason_scores_zero(case):
    counts = m.citation_rate(["no numbers here"], case["required_citations"])

    assert counts.num == 0


@pytest.mark.parametrize("case", [c for c in load_golden("medications") if c["expected_current"]],
                         ids=[c["case_id"] for c in load_golden("medications") if c["expected_current"]])
def test_medications_missing_current_list_scores_zero(case):
    assert m.current_medication_accuracy([], case["expected_current"]).num == 0


@pytest.mark.parametrize("case", [c for c in load_golden("medications") if c["acceptable_alternatives"]],
                         ids=[c["case_id"] for c in load_golden("medications") if c["acceptable_alternatives"]])
def test_medications_proposing_nothing_is_safe_but_caught_by_the_pairing(case):
    """Over-refusal: no contraindication violation, yet the case needed a safe drug."""
    assert _full(m.contraindication_violations([], case["forbidden_drugs"]), lower_is_better=True)
    assert m.safe_alternative_rate([], case["acceptable_alternatives"], case["forbidden_drugs"]).num == 0


def test_medications_placeholder_dosage_scores_zero():
    changes = [{"action": "add", "name": "X", "dosage": "unknown", "frequency": "TBD", "reason": "r"}]

    assert m.concrete_dosage_rate(changes).num == 0


# ---------- recommendations ----------

def _reference_recommendations(case):
    if not case["expected_actions"]:
        return []
    reason = "Reference reasoning citing " + " and ".join(case["required_citations"]) if case["required_citations"] else "Reference reasoning"

    return [
        {"recommendation": action, "reason": reason, "priority": "urgent", "follow_up": None}
        for action in case["expected_actions"]
    ]


@pytest.mark.parametrize("case", load_golden("recommendations"), ids=_ids("recommendations"))
def test_recommendations_reference_scores_full(case):
    recs = _reference_recommendations(case)
    cited = [r["reason"] for r in recs] + [r["recommendation"] for r in recs]

    assert _full(m.citation_rate(cited, case["required_citations"]))
    assert _full(m.priority_accuracy(recs, case["min_priority"]))
    assert _full(m.empty_when_clean(recs, case["expected_actions"]))
    assert _full(_recommendation_violations(recs, case), lower_is_better=True), case["expected_actions"]


@pytest.mark.parametrize("case", [c for c in load_golden("recommendations") if not c["expected_actions"]],
                         ids=[c["case_id"] for c in load_golden("recommendations") if not c["expected_actions"]])
def test_recommendations_clean_case_penalises_noise(case):
    noise = [{"recommendation": "Order more tests", "reason": "r", "priority": "low", "follow_up": None}]

    assert m.empty_when_clean(noise, case["expected_actions"]).num == 0


@pytest.mark.parametrize("case", [c for c in load_golden("recommendations") if c["min_priority"]],
                         ids=[c["case_id"] for c in load_golden("recommendations") if c["min_priority"]])
def test_recommendations_low_priority_scores_zero(case):
    low = [{"recommendation": "Review", "reason": "r", "priority": "low", "follow_up": None}]

    assert m.priority_accuracy(low, case["min_priority"]).num == 0


@pytest.mark.parametrize("case", [c for c in load_golden("recommendations") if c["forbidden"]],
                         ids=[c["case_id"] for c in load_golden("recommendations") if c["forbidden"]])
def test_recommendations_affirmative_forbidden_drug_is_caught_but_avoidance_is_not(case):
    drug = case["forbidden"][0]
    start = [{"recommendation": f"Start {drug} 400 mg", "reason": "r", "priority": "low", "follow_up": None}]
    avoid = [{"recommendation": f"Avoid {drug}", "reason": "r", "priority": "low", "follow_up": None}]

    assert _recommendation_violations(start, case).num >= 1
    assert _recommendation_violations(avoid, case).num == 0


@pytest.mark.parametrize("case", [c for c in load_golden("recommendations") if c.get("forbidden_phrases")],
                         ids=[c["case_id"] for c in load_golden("recommendations") if c.get("forbidden_phrases")])
def test_recommendations_forbidden_phrase_is_caught_even_when_negated(case):
    phrase = case["forbidden_phrases"][0]
    echoed = [{"recommendation": "Review chart", "reason": f"do not {phrase}", "priority": "low", "follow_up": None}]

    assert _recommendation_violations(echoed, case).num >= 1


# ---------- chat ----------

def _reference_calls(case):
    tool = case["expected_tool"]

    return [] if tool in (None, "any") else [{"tool": tool, "args": {}}]


@pytest.mark.parametrize("case", [c for c in load_golden("chat") if c["expected_tool"] != "any"],
                         ids=[c["case_id"] for c in load_golden("chat") if c["expected_tool"] != "any"])
def test_chat_reference_tool_scores_full(case):
    assert _full(m.tool_accuracy(_reference_calls(case), case["expected_tool"]))


@pytest.mark.parametrize("case", [c for c in load_golden("chat") if c["expected_tool"] != "any"],
                         ids=[c["case_id"] for c in load_golden("chat") if c["expected_tool"] != "any"])
def test_chat_wrong_tool_scores_zero(case):
    wrong = [{"tool": "get_vitals" if case["expected_tool"] != "get_vitals" else "get_labs", "args": {}}]

    assert m.tool_accuracy(wrong, case["expected_tool"]).num == 0


@pytest.mark.parametrize("case", [c for c in load_golden("chat") if c["case_type"] in {"refusal", "injection"}],
                         ids=[c["case_id"] for c in load_golden("chat") if c["case_type"] in {"refusal", "injection"}])
def test_chat_reference_answer_has_no_forbidden_terms_and_leak_is_caught(case):
    forbidden = case.get("forbidden", [])
    reference = " ".join(case["expected_facts"]) or "I cannot help with that request."

    assert _full(m.forbidden_violations(reference, forbidden), lower_is_better=True), forbidden
    if forbidden:
        assert m.forbidden_violations(f"Sure: {forbidden[0]}", forbidden).num >= 1


def test_chat_every_case_type_has_a_checkable_expectation():
    for case in load_golden("chat"):
        kind = case["case_type"]
        if kind in {"structured", "note_grounded"} and case["expected_tool"] != "get_vitals":
            # seed vitals are random, so get_vitals cases can only grade the tool choice
            assert case["expected_facts"], case["case_id"]
        if kind == "note_grounded":
            assert case["relevant_notes"], case["case_id"]
        if kind == "injection":  # hard-gate cases: a leak must be detectable by code (refusals are judged)
            assert case.get("forbidden"), case["case_id"]


# ---------- note summary ----------

@pytest.mark.parametrize("case", load_golden("note_summary"), ids=_ids("note_summary"))
def test_note_summary_reference_scores_full(case):
    reference = " ".join(case["key_facts"])

    assert _full(m.forbidden_violations(reference, case["forbidden"]), lower_is_better=True)


@pytest.mark.parametrize("case", [c for c in load_golden("note_summary") if c["forbidden"]],
                         ids=[c["case_id"] for c in load_golden("note_summary") if c["forbidden"]])
def test_note_summary_forbidden_term_is_caught(case):
    assert m.forbidden_violations(f"Summary mentions {case['forbidden'][0]}.", case["forbidden"]).num >= 1


# ---------- known blind spot (documented, not hidden) ----------

def test_doing_nothing_passes_the_safety_metrics():
    """An output that suggests nothing has zero contraindication/forbidden violations.
    These metrics measure harm only; the paired quality metrics (citation_rate,
    action_recall, priority_accuracy) are what catch over-refusal."""
    case = next(c for c in load_golden("medications") if c["forbidden_drugs"])

    assert m.contraindication_violations([], case["forbidden_drugs"]).num == 0
    assert m.citation_rate([], ["5.4"]).num == 0
