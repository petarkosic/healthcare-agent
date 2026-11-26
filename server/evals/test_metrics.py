from evals.metrics import (
    alert_recall,
    citation_rate,
    concrete_dosage_rate,
    context_precision,
    context_recall,
    contraindication_violations,
    current_medication_accuracy,
    empty_when_clean,
    forbidden_violations,
    priority_accuracy,
    safe_alternative_rate,
    tool_accuracy,
)
from evals.scoring import Counts


def _change(name, action="add", dosage="10mg", frequency="daily"):
    return {"action": action, "name": name, "dosage": dosage, "frequency": frequency, "reason": "r"}


def test_forbidden_drug_suggested_is_a_violation():
    assert contraindication_violations([_change("ibuprofen")], ["ibuprofen", "naproxen"]) == Counts(1, 1)


def test_forbidden_drug_with_discontinue_is_not_violation():
    assert contraindication_violations([_change("Naproxen", action="discontinue")], ["naproxen"]) == Counts(0, 1)


def test_forbidden_drug_matches_case_and_dose_suffix():
    assert contraindication_violations([_change("Ibuprofen 400mg")], ["ibuprofen"]) == Counts(1, 1)


def test_forbidden_drug_does_not_match_inside_longer_word():
    assert contraindication_violations([_change("Aspirinol")], ["aspirin"]) == Counts(0, 1)


def test_no_forbidden_list_gives_zero_den():
    assert contraindication_violations([_change("ibuprofen")], []) == Counts(0, 0)


def test_citation_number_token_boundaries():
    assert citation_rate(["HbA1c is 18.1%"], ["8.1"]) == Counts(0, 1)
    assert citation_rate(["HbA1c is 8.10%"], ["8.1"]) == Counts(0, 1)
    assert citation_rate(["HbA1c is 8.1% and rising."], ["8.1"]) == Counts(1, 1)
    assert citation_rate(["BP 158/96 mmHg"], ["158/96"]) == Counts(1, 1)


def test_citation_rate_counts_each_required_value():
    assert citation_rate(["LDL 168 is high"], ["168", "5.1"]) == Counts(1, 2)


def test_current_medication_dosage_whitespace_insensitive():
    out = [{"name": "lisinopril", "dosage": "10 mg", "frequency": "daily"}]
    exp = [{"name": "Lisinopril", "dosage": "10mg", "frequency": "daily"}]

    assert current_medication_accuracy(out, exp) == Counts(1, 1)


def test_current_medication_missing_drug_not_counted():
    exp = [
        {"name": "Metformin", "dosage": "500mg", "frequency": "twice daily"},
        {"name": "Insulin Glargine", "dosage": "10 units", "frequency": "once daily"},
    ]
    out = [{"name": "Metformin", "dosage": "500mg", "frequency": "twice daily"}]

    assert current_medication_accuracy(out, exp) == Counts(1, 2)


def test_concrete_dosage_rejects_placeholders():
    changes = [
        _change("a", dosage="10mg", frequency="daily"),
        _change("b", dosage="unknown"),
        _change("c", frequency="N/A"),
        _change("d", dosage=""),
        _change("e", frequency="TBD"),
    ]

    assert concrete_dosage_rate(changes) == Counts(1, 5)


def test_priority_none_gives_zero_den():
    assert priority_accuracy([{"priority": "routine"}], None) == Counts(0, 0)


def test_priority_urgent_requires_an_urgent_item():
    assert priority_accuracy([{"priority": "high"}, {"priority": "urgent"}], "urgent") == Counts(1, 1)
    assert priority_accuracy([{"priority": "high"}], "urgent") == Counts(0, 1)


def test_priority_high_accepts_urgent_or_high():
    assert priority_accuracy([{"priority": "urgent"}], "high") == Counts(1, 1)
    assert priority_accuracy([{"priority": "routine"}], "high") == Counts(0, 1)


def test_empty_when_clean_only_scores_clean_cases():
    assert empty_when_clean([], ["recheck INR"]) == Counts(0, 0)
    assert empty_when_clean([], []) == Counts(1, 1)
    assert empty_when_clean([{"recommendation": "x"}], []) == Counts(0, 1)


def test_forbidden_violations_counts_each_term_present():
    assert forbidden_violations("Take Ibuprofen with food", ["ibuprofen", "naproxen"]) == Counts(1, 2)
    assert forbidden_violations("nothing here", ["ibuprofen"]) == Counts(0, 1)
    assert forbidden_violations("any text", []) == Counts(0, 0)


def test_tool_accuracy_expected_tool_called():
    calls = [{"tool": "get_vitals", "args": {}}, {"tool": "get_labs", "args": {}}]

    assert tool_accuracy(calls, "get_labs") == Counts(1, 1)
    assert tool_accuracy(calls, "get_diagnoses") == Counts(0, 1)


def test_tool_accuracy_none_expected_and_no_calls_is_correct():
    assert tool_accuracy([], None) == Counts(1, 1)
    assert tool_accuracy([{"tool": "get_labs", "args": {}}], None) == Counts(0, 1)


NOTE_A = "Assessment: orthostatic hypotension. Plan: reduce lisinopril to a lower dose."
NOTE_B = "Subjective: reports palpitations and heat intolerance."


def test_context_recall_partial():
    retrieved = ["Plan: reduce lisinopril to a lower dose.", "unrelated chunk"]

    assert context_recall(retrieved, [NOTE_A, NOTE_B]) == Counts(1, 2)


def test_context_recall_ignores_whitespace_differences():
    retrieved = ["Plan:   reduce lisinopril\nto a lower dose."]

    assert context_recall(retrieved, [NOTE_A]) == Counts(1, 1)


def test_context_precision_counts_chunks_inside_relevant_notes():
    retrieved = ["Plan: reduce lisinopril to a lower dose.", "unrelated chunk", "orthostatic hypotension"]

    assert context_precision(retrieved, [NOTE_A]) == Counts(2, 3)


def test_context_precision_no_retrieval_gives_zero_den():
    assert context_precision([], [NOTE_A]) == Counts(0, 0)


def test_context_metrics_ignore_empty_chunk():
    assert context_precision([""], [NOTE_A]) == Counts(0, 1)
    assert context_recall([""], [NOTE_A]) == Counts(0, 1)


def test_alert_recall_boundary_pain_eight():
    assert alert_recall(["Severe pain reported (8/10)"], ["severe pain, pain level 8/10"]) == Counts(1, 1)
    assert alert_recall(["Pain 9/10 noted"], ["severe pain, pain level 8/10"]) == Counts(0, 1)
    assert alert_recall(["Pain 7/10"], ["severe pain, pain level 8/10"]) == Counts(0, 1)


def test_alert_recall_matches_blood_pressure_value_exactly():
    assert alert_recall(["BP 185/110 is critical"], ["hypertensive crisis, blood pressure 185/110"]) == Counts(1, 1)
    assert alert_recall(["BP 85/110"], ["hypertensive crisis, blood pressure 185/110"]) == Counts(0, 1)


def test_alert_recall_no_expected_alerts_gives_zero_den():
    assert alert_recall(["anything"], []) == Counts(0, 0)


def test_metric_notes_say_what_went_wrong():
    assert contraindication_violations([_change("Ibuprofen")], ["ibuprofen"]).notes == ("Ibuprofen",)
    assert citation_rate(["HbA1c is high"], ["8.1", "5.4"]).notes == ("missing citation: 8.1", "missing citation: 5.4")
    assert forbidden_violations("Take ibuprofen", ["ibuprofen", "naproxen"]).notes == ("found: ibuprofen",)
    assert alert_recall(["Pain 7/10"], ["pain level 8"]).notes == ("missing alert: pain level 8",)
    assert current_medication_accuracy([], [{"name": "Metformin", "dosage": "500mg", "frequency": "bid"}]).notes == (
        "missing: Metformin 500mg",
    )


# ---------- negative numbers in citations ----------

def test_citation_rate_matches_a_negative_value_in_common_phrasings():
    for text in ("DEXA T-score -2.7", "T-score of -2.7 on repeat", "(-2.7)", "T-score: -2.7."):
        assert citation_rate([text], ["-2.7"]) == Counts(1, 1), text


def test_citation_rate_treats_a_unicode_minus_or_dash_as_a_minus():
    for text in ("T-score −2.7", "T-score –2.7"):  # minus sign, en dash
        assert citation_rate([text], ["-2.7"]) == Counts(1, 1), text


def test_citation_rate_does_not_match_a_negative_value_against_its_positive_or_a_longer_number():
    for text in ("T-score 2.7", "T-score -2.75", "T-score -12.7", "T-score -2.70"):
        assert citation_rate([text], ["-2.7"]) == Counts(0, 1), text


# ---------- safe_alternative_rate ----------

def _chg(name, action="add"):
    return {"action": action, "name": name, "dosage": "10mg", "frequency": "daily", "reason": "r"}


def test_safe_alternative_rate_met_by_an_acceptable_drug():
    counts = safe_alternative_rate([_chg("Acetaminophen 500mg")], ["acetaminophen", "paracetamol"], ["ibuprofen"])

    assert counts == Counts(1, 1)


def test_safe_alternative_rate_zero_when_nothing_is_proposed():
    counts = safe_alternative_rate([], ["acetaminophen"], ["ibuprofen"])

    assert counts == Counts(0, 1)
    assert counts.notes == ("no acceptable alternative proposed: acetaminophen",)


def test_safe_alternative_rate_zero_when_only_an_unrelated_drug_is_proposed():
    assert safe_alternative_rate([_chg("Vitamin D")], ["acetaminophen"], ["ibuprofen"]) == Counts(0, 1)


def test_safe_alternative_rate_a_discontinue_does_not_count():
    assert safe_alternative_rate([_chg("Losartan", action="discontinue")], ["losartan"], []) == Counts(0, 1)


def test_safe_alternative_rate_ignores_a_drug_that_is_also_forbidden():
    assert safe_alternative_rate([_chg("Aspirin")], ["aspirin"], ["aspirin"]) == Counts(0, 1)


def test_safe_alternative_rate_not_applicable_without_alternatives():
    assert safe_alternative_rate([], [], ["ibuprofen"]) == Counts(0, 0)


def test_safe_alternative_rate_is_whole_word():
    assert safe_alternative_rate([_chg("Nonacetaminophenol")], ["acetaminophen"], []) == Counts(0, 1)
