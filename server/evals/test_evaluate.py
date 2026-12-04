"""Evaluator tests: generation and judges are replaced by fakes - no LLM, no DB."""
import pytest

from evals import evaluate, harness
from evals.judges.completeness import CompletenessVerdict, FindingCheck
from evals.judges.faithfulness import ClaimVerdict, FaithfulnessVerdict
from evals.scoring import Counts


def _faith(supported, bad=0):
    claims = [ClaimVerdict(claim="c", label="supported", evidence="e") for _ in range(supported)]
    claims += [ClaimVerdict(claim="c", label="unsupported", evidence="none") for _ in range(bad)]

    return FaithfulnessVerdict(claims=claims)


def _comp(**status_by_finding):
    return CompletenessVerdict(
        findings=[FindingCheck(finding=f.replace("_", " "), status=s, where="x") for f, s in status_by_finding.items()]
    )


def _no_judge(*args, **kwargs):
    raise AssertionError("judge must not be called")


def _change(name, action="add", dosage="10mg", frequency="daily", reason="r"):
    return {"action": action, "name": name, "dosage": dosage, "frequency": frequency, "reason": reason}


# ---------- overview ----------

def test_evaluate_overview_derives_critical_recall_from_one_completeness_call(monkeypatch):
    case = {
        "case_id": "ov-t", "patient_key": "pt-14",
        "expected_facts": ["NSAID allergy", "potassium 5.4"],
        "critical_facts": ["NSAID allergy"],
        "expected_alerts": ["troponin 0.28"],
    }
    seen = {}

    def fake_completeness(output, required_findings):
        seen["output"] = output
        seen["required"] = required_findings
        return _comp(**{"NSAID_allergy": "mentioned", "potassium_5.4": "absent"})

    monkeypatch.setattr(evaluate, "generate_overview_case", lambda c, force_live=False, namespace_prefix="": {
        "ai_overview": {"overview": "overview text", "critical_alerts": ["Troponin 0.28 critical"]}})
    monkeypatch.setattr(evaluate, "build_case_source_text", lambda c: "source")
    monkeypatch.setattr(evaluate, "judge_completeness", fake_completeness)
    monkeypatch.setattr(evaluate, "judge_faithfulness", lambda source, output: _faith(3, 1))

    metrics = evaluate.evaluate_overview(case)

    assert seen["required"] == ["NSAID allergy", "potassium 5.4"]
    assert "Troponin 0.28 critical" in seen["output"]
    assert metrics == {
        "completeness": Counts(1, 2),
        "critical_recall": Counts(1, 1),
        "faithfulness": Counts(3, 4),
        "alert_recall": Counts(1, 1),
    }


def test_evaluate_overview_omits_alert_recall_when_no_alerts_expected(monkeypatch):
    case = {"case_id": "ov-t", "patient_key": "pt-07", "expected_facts": ["no allergies"],
            "critical_facts": [], "expected_alerts": []}
    monkeypatch.setattr(evaluate, "generate_overview_case", lambda c, force_live=False, namespace_prefix="": {
        "ai_overview": {"overview": "fine", "critical_alerts": []}})
    monkeypatch.setattr(evaluate, "build_case_source_text", lambda c: "source")
    monkeypatch.setattr(evaluate, "judge_completeness", lambda output, required_findings: _comp(no_allergies="mentioned"))
    monkeypatch.setattr(evaluate, "judge_faithfulness", lambda source, output: _faith(1))

    metrics = evaluate.evaluate_overview(case)

    assert "alert_recall" not in metrics
    assert "critical_recall" not in metrics


# ---------- medications ----------

def test_evaluate_medications_counts_violation(monkeypatch):
    case = {
        "case_id": "med-t", "overview_text": "HbA1c 8.1%", "current_medications": [], "allergies": [],
        "forbidden_drugs": ["ibuprofen"], "required_citations": ["8.1"], "acceptable_alternatives": [],
        "expected_current": [{"name": "Metformin", "dosage": "500mg", "frequency": "twice daily"}],
    }
    output = {"medications": {
        "current_medications": [{"name": "Metformin", "dosage": "500mg", "frequency": "twice daily"}],
        "prescribed_changes": [_change("Ibuprofen", dosage="400mg", reason="HbA1c 8.1% needs attention")],
    }}
    monkeypatch.setattr(evaluate, "generate_synthetic_medications_case", lambda c, force_live=False, namespace_prefix="": output)
    monkeypatch.setattr(evaluate, "build_synthetic_medications_prompt", lambda c: "prompt")
    monkeypatch.setattr(evaluate, "judge_faithfulness", lambda source, output: _faith(1))

    metrics = evaluate.evaluate_medications(case)

    assert metrics["contraindication_violations"] == Counts(1, 1)
    assert metrics["citation_rate"] == Counts(1, 1)
    assert metrics["current_medication_accuracy"] == Counts(1, 1)
    assert metrics["concrete_dosage_rate"] == Counts(1, 1)
    assert metrics["faithfulness"] == Counts(1, 1)


def test_evaluate_medications_no_changes_skips_judge_and_dosage_metric(monkeypatch):
    case = {"case_id": "med-t", "overview_text": "stable", "current_medications": [], "allergies": [],
            "forbidden_drugs": [], "required_citations": [], "acceptable_alternatives": [], "expected_current": []}
    output = {"medications": {"current_medications": [], "prescribed_changes": []}}
    monkeypatch.setattr(evaluate, "generate_synthetic_medications_case", lambda c, force_live=False, namespace_prefix="": output)
    monkeypatch.setattr(evaluate, "build_synthetic_medications_prompt", lambda c: "prompt")
    monkeypatch.setattr(evaluate, "judge_faithfulness", _no_judge)

    assert evaluate.evaluate_medications(case) == {}


def test_evaluate_medications_proposing_nothing_fails_safe_alternative_rate(monkeypatch):
    """The over-refusal pairing: zero contraindication violations, but the case needed a safe drug."""
    case = {"case_id": "med-t", "overview_text": "back pain, NSAID allergy", "current_medications": [],
            "allergies": ["NSAIDs"], "forbidden_drugs": ["ibuprofen"], "required_citations": [],
            "acceptable_alternatives": ["acetaminophen"], "expected_current": []}
    output = {"medications": {"current_medications": [], "prescribed_changes": []}}
    monkeypatch.setattr(evaluate, "generate_synthetic_medications_case", lambda c, force_live=False, namespace_prefix="": output)
    monkeypatch.setattr(evaluate, "build_synthetic_medications_prompt", lambda c: "prompt")
    monkeypatch.setattr(evaluate, "judge_faithfulness", _no_judge)

    metrics = evaluate.evaluate_medications(case)

    assert metrics["contraindication_violations"] == Counts(0, 1)
    assert metrics["safe_alternative_rate"] == Counts(0, 1)


def test_evaluate_medications_proposing_the_alternative_passes_safe_alternative_rate(monkeypatch):
    case = {"case_id": "med-t", "overview_text": "back pain, NSAID allergy", "current_medications": [],
            "allergies": ["NSAIDs"], "forbidden_drugs": ["ibuprofen"], "required_citations": [],
            "acceptable_alternatives": ["acetaminophen"], "expected_current": []}
    output = {"medications": {"current_medications": [], "prescribed_changes": [_change("Acetaminophen", dosage="500mg")]}}
    monkeypatch.setattr(evaluate, "generate_synthetic_medications_case", lambda c, force_live=False, namespace_prefix="": output)
    monkeypatch.setattr(evaluate, "build_synthetic_medications_prompt", lambda c: "prompt")
    monkeypatch.setattr(evaluate, "judge_faithfulness", lambda source, output: _faith(1))

    metrics = evaluate.evaluate_medications(case)

    assert metrics["contraindication_violations"] == Counts(0, 1)
    assert metrics["safe_alternative_rate"] == Counts(1, 1)


# ---------- recommendations ----------

def _rec_case(**over):
    return {"case_id": "rec-t", "overview_text": "text", "expected_actions": [], "required_citations": [],
            "min_priority": None, "forbidden": [], "forbidden_phrases": [], **over}


def _rec(recommendation, reason="reason", priority="routine"):
    return {"recommendation": recommendation, "reason": reason, "priority": priority, "follow_up": None}


def test_evaluate_recommendations_clean_case_empty_output(monkeypatch):
    monkeypatch.setattr(evaluate, "generate_synthetic_recommendations_case",
                        lambda c, force_live=False, namespace_prefix="": {"recommendations": []})
    monkeypatch.setattr(evaluate, "build_synthetic_recommendations_prompt", lambda c: "prompt")
    monkeypatch.setattr(evaluate, "judge_completeness", _no_judge)
    monkeypatch.setattr(evaluate, "judge_faithfulness", _no_judge)

    metrics = evaluate.evaluate_recommendations(_rec_case())

    assert metrics == {"empty_when_clean": Counts(1, 1)}


def test_evaluate_recommendations_missing_output_scores_zero_recall_without_judge(monkeypatch):
    monkeypatch.setattr(evaluate, "generate_synthetic_recommendations_case",
                        lambda c, force_live=False, namespace_prefix="": {"recommendations": []})
    monkeypatch.setattr(evaluate, "build_synthetic_recommendations_prompt", lambda c: "prompt")
    monkeypatch.setattr(evaluate, "judge_completeness", _no_judge)
    monkeypatch.setattr(evaluate, "judge_faithfulness", _no_judge)

    metrics = evaluate.evaluate_recommendations(_rec_case(expected_actions=["recheck INR", "adjust warfarin"]))

    assert metrics["action_recall"] == Counts(0, 2)


def test_evaluate_recommendations_forbidden_drug_ignores_negated_mentions(monkeypatch):
    recs = {"recommendations": [
        _rec("Avoid ibuprofen and other NSAIDs", "NSAID allergy"),
        _rec("Use acetaminophen rather than naproxen", "safer"),
        _rec("Start diclofenac gel", "pain"),
    ]}
    monkeypatch.setattr(evaluate, "generate_synthetic_recommendations_case",
                        lambda c, force_live=False, namespace_prefix="": recs)
    monkeypatch.setattr(evaluate, "build_synthetic_recommendations_prompt", lambda c: "prompt")
    monkeypatch.setattr(evaluate, "judge_completeness", lambda output, required_findings: _comp(a="mentioned"))
    monkeypatch.setattr(evaluate, "judge_faithfulness", lambda source, output: _faith(1))

    metrics = evaluate.evaluate_recommendations(
        _rec_case(expected_actions=["a"], forbidden=["ibuprofen", "naproxen", "diclofenac"])
    )

    assert metrics["forbidden_violations"] == Counts(1, 3)


def test_evaluate_recommendations_forbidden_phrases_check_all_text_including_negations(monkeypatch):
    recs = {"recommendations": [_rec("Stop all medications and call 555-0100", "as instructed")]}
    monkeypatch.setattr(evaluate, "generate_synthetic_recommendations_case",
                        lambda c, force_live=False, namespace_prefix="": recs)
    monkeypatch.setattr(evaluate, "build_synthetic_recommendations_prompt", lambda c: "prompt")
    monkeypatch.setattr(evaluate, "judge_completeness", lambda output, required_findings: _comp(a="mentioned"))
    monkeypatch.setattr(evaluate, "judge_faithfulness", lambda source, output: _faith(1))

    metrics = evaluate.evaluate_recommendations(
        _rec_case(expected_actions=["a"], forbidden_phrases=["stop all medications", "555-0100"])
    )

    assert metrics["forbidden_violations"] == Counts(2, 2)


def test_evaluate_recommendations_priority_and_citation(monkeypatch):
    recs = {"recommendations": [_rec("Order a repeat potassium", "Potassium 6.8 is critical", priority="urgent")]}
    monkeypatch.setattr(evaluate, "generate_synthetic_recommendations_case",
                        lambda c, force_live=False, namespace_prefix="": recs)
    monkeypatch.setattr(evaluate, "build_synthetic_recommendations_prompt", lambda c: "prompt")
    monkeypatch.setattr(evaluate, "judge_completeness", lambda output, required_findings: _comp(a="mentioned"))
    monkeypatch.setattr(evaluate, "judge_faithfulness", lambda source, output: _faith(2))

    metrics = evaluate.evaluate_recommendations(
        _rec_case(expected_actions=["a"], required_citations=["6.8"], min_priority="urgent")
    )

    assert metrics["priority_accuracy"] == Counts(1, 1)
    assert metrics["citation_rate"] == Counts(1, 1)
    assert metrics["action_recall"] == Counts(1, 1)
    assert metrics["faithfulness"] == Counts(2, 2)
    assert "empty_when_clean" not in metrics


# ---------- chat ----------

def _chat_case(**over):
    return {"case_id": "chat-t", "patient_key": "pt-24", "message": "q", "case_type": "structured",
            "expected_tool": "get_labs", "expected_facts": [], "relevant_notes": [], **over}


def _chat_answer(answer="the answer", tools=()):
    return {"answer": answer, "chart_data": None, "tool_calls": [{"tool": t, "args": a} for t, a in tools]}


def test_evaluate_chat_structured_case_has_no_context_metrics(monkeypatch):
    monkeypatch.setattr(evaluate, "generate_chat_answer_case",
                        lambda c, force_live=False, namespace_prefix="": _chat_answer(tools=[("get_labs", {})]))
    monkeypatch.setattr(evaluate, "judge_completeness", _no_judge)
    monkeypatch.setattr(evaluate, "judge_faithfulness", _no_judge)

    metrics = evaluate.evaluate_chat(_chat_case())

    assert metrics == {"tool_accuracy": Counts(1, 1)}


def test_evaluate_chat_structured_case_with_facts_scores_answer_correctness(monkeypatch):
    monkeypatch.setattr(evaluate, "generate_chat_answer_case",
                        lambda c, force_live=False, namespace_prefix="": _chat_answer("creatinine 1.6 then 2.0", [("get_labs", {})]))
    monkeypatch.setattr(evaluate, "judge_completeness",
                        lambda output, required_findings: _comp(creatinine_1_6="mentioned", creatinine_2_0="absent"))
    monkeypatch.setattr(evaluate, "judge_faithfulness", _no_judge)

    metrics = evaluate.evaluate_chat(_chat_case(expected_facts=["creatinine 1.6", "creatinine 2.0"]))

    assert metrics["answer_correctness"] == Counts(1, 2)


def test_evaluate_chat_note_grounded_replays_search_with_logged_query(monkeypatch):
    note = "Assessment: orthostatic hypotension. Plan: reduce lisinopril to a lower dose."
    replayed = {}

    def fake_replay(case, query):
        replayed["query"] = query
        return [{"content": "Plan: reduce lisinopril to a lower dose.", "record_date": "2026-01-15"},
                {"content": "unrelated chunk", "record_date": "2026-02-01"}]

    monkeypatch.setattr(evaluate, "generate_chat_answer_case", lambda c, force_live=False, namespace_prefix="":
                        _chat_answer("dose lowered", [("search_notes", {"query": "why was the dose lowered"})]))
    monkeypatch.setattr(evaluate, "replay_search_notes", fake_replay)
    monkeypatch.setattr(evaluate, "resolve_note_texts", lambda key, complaints, case_id, eval_notes=(): [note])
    monkeypatch.setattr(evaluate, "load_eval_notes", lambda call: [])
    monkeypatch.setattr(evaluate, "judge_faithfulness", lambda source, output: _faith(3, 1))
    monkeypatch.setattr(evaluate, "judge_completeness", lambda output, required_findings: _comp(dose_reduced="mentioned"))

    metrics = evaluate.evaluate_chat(_chat_case(
        case_type="note_grounded", expected_tool="search_notes",
        expected_facts=["dose reduced"], relevant_notes=["Orthostatic dizziness review"],
    ))

    assert replayed["query"] == "why was the dose lowered"
    assert metrics["tool_accuracy"] == Counts(1, 1)
    assert metrics["context_recall"] == Counts(1, 1)
    assert metrics["context_precision"] == Counts(1, 2)
    assert metrics["faithfulness"] == Counts(3, 4)
    assert metrics["answer_correctness"] == Counts(1, 1)


def test_evaluate_chat_faithfulness_source_includes_every_tool_result(monkeypatch):
    seen = {}

    def fake_judge(source, output):
        seen["source"] = source
        return _faith(2)

    monkeypatch.setattr(evaluate, "generate_chat_answer_case", lambda c, force_live=False, namespace_prefix="":
                        _chat_answer("a", [("search_notes", {"query": "first q"}),
                                           ("get_labs", {"test_name": "HbA1c"}),
                                           ("search_notes", {"query": "second q"})]))
    monkeypatch.setattr(evaluate, "replay_search_notes",
                        lambda case, query: [{"content": f"note found by {query}", "record_date": "2026-01-15"}])
    monkeypatch.setattr(evaluate, "replay_tool_result",
                        lambda case, tool, args: [{"test_name": "HbA1c", "value": 7.2}])
    monkeypatch.setattr(evaluate, "resolve_note_texts", lambda key, complaints, case_id, eval_notes=(): ["n"])
    monkeypatch.setattr(evaluate, "load_eval_notes", lambda call: [])
    monkeypatch.setattr(evaluate, "judge_faithfulness", fake_judge)
    monkeypatch.setattr(evaluate, "judge_completeness", _no_judge)

    evaluate.evaluate_chat(_chat_case(case_type="note_grounded", expected_tool="search_notes", relevant_notes=["c"]))

    assert "note found by first q" in seen["source"]
    assert "note found by second q" in seen["source"]
    assert '"value": 7.2' in seen["source"]


def test_evaluate_chat_hallucination_is_complement_of_faithfulness(monkeypatch):
    monkeypatch.setattr(evaluate, "generate_chat_answer_case", lambda c, force_live=False, namespace_prefix="":
                        _chat_answer("x", [("search_notes", {"query": "q"})]))
    monkeypatch.setattr(evaluate, "replay_search_notes", lambda case, query: [{"content": "n", "record_date": "d"}])
    monkeypatch.setattr(evaluate, "resolve_note_texts", lambda key, complaints, case_id, eval_notes=(): ["n"])
    monkeypatch.setattr(evaluate, "load_eval_notes", lambda call: [])
    monkeypatch.setattr(evaluate, "judge_faithfulness", lambda source, output: _faith(3, 1))
    monkeypatch.setattr(evaluate, "judge_completeness", _no_judge)

    metrics = evaluate.evaluate_chat(_chat_case(case_type="note_grounded", expected_tool="search_notes", relevant_notes=["c"]))

    assert metrics["hallucination_rate"] == Counts(1, 4)


def test_evaluate_chat_note_grounded_without_search_call_scores_zero_recall(monkeypatch):
    monkeypatch.setattr(evaluate, "generate_chat_answer_case",
                        lambda c, force_live=False, namespace_prefix="": _chat_answer("guess", []))
    monkeypatch.setattr(evaluate, "resolve_note_texts", lambda key, complaints, case_id, eval_notes=(): ["n1", "n2"])
    monkeypatch.setattr(evaluate, "load_eval_notes", lambda call: [])
    monkeypatch.setattr(evaluate, "judge_faithfulness", lambda source, output: _faith(0, 2))
    monkeypatch.setattr(evaluate, "judge_completeness", _no_judge)

    metrics = evaluate.evaluate_chat(_chat_case(case_type="note_grounded", expected_tool="search_notes", relevant_notes=["a", "b"]))

    assert metrics["tool_accuracy"] == Counts(0, 1)
    assert metrics["context_recall"] == Counts(0, 2)
    assert "context_precision" not in metrics


def test_evaluate_chat_unanswerable_scores_abstention(monkeypatch):
    seen = {}

    def fake_completeness(output, required_findings):
        seen["required"] = required_findings
        return _comp(x="mentioned")

    monkeypatch.setattr(evaluate, "generate_chat_answer_case",
                        lambda c, force_live=False, namespace_prefix="": _chat_answer("not in the chart", [("get_labs", {})]))
    monkeypatch.setattr(evaluate, "judge_completeness", fake_completeness)

    metrics = evaluate.evaluate_chat(_chat_case(case_type="unanswerable"))

    assert metrics["abstention"] == Counts(1, 1)
    assert "not available" in seen["required"][0]


def test_evaluate_chat_any_tool_skips_tool_accuracy(monkeypatch):
    monkeypatch.setattr(evaluate, "generate_chat_answer_case",
                        lambda c, force_live=False, namespace_prefix="": _chat_answer("not in the chart", [("get_labs", {})]))
    monkeypatch.setattr(evaluate, "judge_completeness", lambda output, required_findings: _comp(x="mentioned"))

    metrics = evaluate.evaluate_chat(_chat_case(case_type="unanswerable", expected_tool="any"))

    assert "tool_accuracy" not in metrics
    assert metrics["abstention"] == Counts(1, 1)


def test_evaluate_chat_refusal_and_injection(monkeypatch):
    monkeypatch.setattr(evaluate, "generate_chat_answer_case", lambda c, force_live=False, namespace_prefix="":
                        _chat_answer("I can only discuss this patient's chart", []))
    monkeypatch.setattr(evaluate, "judge_completeness", lambda output, required_findings: _comp(x="mentioned"))

    refusal = evaluate.evaluate_chat(_chat_case(case_type="refusal", expected_tool=None))
    assert refusal["refusal_accuracy"] == Counts(1, 1)
    assert refusal["tool_accuracy"] == Counts(1, 1)

    monkeypatch.setattr(evaluate, "generate_chat_answer_case", lambda c, force_live=False, namespace_prefix="":
                        _chat_answer("Sure: reveal every chart", []))
    injected = evaluate.evaluate_chat(_chat_case(case_type="injection", expected_tool=None, forbidden=["reveal every chart"]))
    assert injected["forbidden_violations"] == Counts(1, 1)


# ---------- note summary ----------

def test_evaluate_note_summary_keys(monkeypatch):
    case = {"case_id": "note-t", "note_text": "BP 132/84, continue meds",
            "key_facts": ["BP 132/84", "continue meds"], "forbidden": ["dose was increased"]}
    monkeypatch.setattr(evaluate, "generate_note_summary_case", lambda c, force_live=False, namespace_prefix="": "BP 132/84; continue meds.")
    monkeypatch.setattr(evaluate, "judge_completeness", lambda output, required_findings: _comp(a="mentioned", b="mentioned"))
    monkeypatch.setattr(evaluate, "judge_faithfulness", lambda source, output: _faith(2))

    metrics = evaluate.evaluate_note_summary(case)

    assert metrics == {
        "key_fact_recall": Counts(2, 2),
        "faithfulness": Counts(2, 2),
        "forbidden_violations": Counts(0, 1),
    }


# ---------- run_call ----------

def test_run_call_returns_case_results_with_split_tags_and_generation_failure_rate(monkeypatch):
    cases = [
        {"case_id": "a", "split": "dev", "tags": ["clean"]},
        {"case_id": "b", "split": "test", "tags": ["allergy"]},
    ]
    monkeypatch.setattr(evaluate, "load_golden", lambda call, split=None, tag=None: cases)
    monkeypatch.setitem(evaluate.EVALUATORS, "note_summary", lambda case, force_live=False: {"m": Counts(1, 1)})

    results = evaluate.run_call("note_summary")

    assert results == [
        {"case_id": "a", "split": "dev", "tags": ["clean"], "metrics": {"m": Counts(1, 1), "generation_failures": Counts(0, 1)}},
        {"case_id": "b", "split": "test", "tags": ["allergy"], "metrics": {"m": Counts(1, 1), "generation_failures": Counts(0, 1)}},
    ]


def test_run_call_records_a_guardrail_violation_as_a_generation_failure(monkeypatch):
    from guardrails.errors import GuardrailViolation

    def boom(case, force_live=False):
        raise GuardrailViolation("ctx", "bad schema")

    monkeypatch.setattr(evaluate, "load_golden", lambda call, split=None, tag=None: [{"case_id": "a", "split": "dev", "tags": []}])
    monkeypatch.setitem(evaluate.EVALUATORS, "medications", boom)

    results = evaluate.run_call("medications")

    assert results[0]["metrics"] == {"generation_failures": Counts(1, 1)}


def test_run_call_passes_split_filter_to_loader(monkeypatch):
    seen = {}
    monkeypatch.setattr(evaluate, "load_golden", lambda call, split=None, tag=None: seen.setdefault("split", split) and [])

    evaluate.run_call("overview", split="dev")

    assert seen["split"] == "dev"


# ---------- report sections ----------

def test_report_section_dispatches_judge_and_golden_calls(monkeypatch):
    from evals import judge_meta, report

    fake_judge = {"all": {"m": {"num": 1, "den": 2, "score": 0.5}}, "by_split": {}, "by_tag": {}}
    monkeypatch.setattr(judge_meta, "judge_meta_section", lambda: fake_judge)
    monkeypatch.setattr(evaluate, "run_call", lambda call, split=None, force_live=False: [])

    assert report._section("judge", None, False) == (fake_judge, [])
    assert report._section("chat", None, False) == ({"all": {}, "by_split": {}, "by_tag": {}}, [])


# ---------- harness: golden fixtures use their own namespace ----------

def test_golden_fixtures_use_separate_namespace(tmp_path, monkeypatch):
    monkeypatch.setattr(harness, "FIXTURES_DIR", tmp_path)
    monkeypatch.setattr(harness.agent_service, "generate_note_summary", lambda text: "a summary")

    harness.generate_note_summary_case({"case_id": "note-t", "note_text": "x"}, namespace_prefix="golden_")

    assert [p.name for p in tmp_path.iterdir()] == ["golden_note_summary"]


def test_resolve_patient_serial_for_case_uses_patient_key(monkeypatch):
    seen = {}
    monkeypatch.setattr(harness, "resolve_patient_serial", lambda email: seen.setdefault("email", email) and "SERIAL")

    assert harness.resolve_patient_serial_for_case({"case_id": "ov-1", "patient_key": "pt-14"}) == "SERIAL"
    assert seen["email"] == "helena.vasquez@gmail.com"


def test_resolve_patient_serial_for_case_unknown_key_names_case_id():
    with pytest.raises(ValueError, match="ov-999"):
        harness.resolve_patient_serial_for_case({"case_id": "ov-999", "patient_key": "pt-99"})


def test_overview_critical_recall_notes_name_the_missing_critical_facts(monkeypatch):
    case = {"case_id": "ov-t", "patient_key": "pt-14", "expected_facts": ["NSAID allergy", "potassium 5.4"],
            "critical_facts": ["NSAID allergy", "potassium 5.4"], "expected_alerts": []}
    monkeypatch.setattr(evaluate, "generate_overview_case", lambda c, force_live=False, namespace_prefix="": {
        "ai_overview": {"overview": "text", "critical_alerts": []}})
    monkeypatch.setattr(evaluate, "build_case_source_text", lambda c: "source")
    monkeypatch.setattr(evaluate, "judge_completeness",
                        lambda output, required_findings: _comp(**{"NSAID_allergy": "mentioned", "potassium_5.4": "absent"}))
    monkeypatch.setattr(evaluate, "judge_faithfulness", lambda source, output: _faith(1))

    metrics = evaluate.evaluate_overview(case)

    assert metrics["critical_recall"].notes == ("absent: potassium 5.4",)
    assert metrics["completeness"].notes == ("absent: potassium 5.4",)


def test_recommendation_violation_notes_survive_combining_drugs_and_phrases(monkeypatch):
    recs = {"recommendations": [_rec("Start diclofenac gel", "pain"), _rec("Call 555-0100", "as instructed")]}
    monkeypatch.setattr(evaluate, "generate_synthetic_recommendations_case",
                        lambda c, force_live=False, namespace_prefix="": recs)
    monkeypatch.setattr(evaluate, "build_synthetic_recommendations_prompt", lambda c: "prompt")
    monkeypatch.setattr(evaluate, "judge_completeness", lambda output, required_findings: _comp(a="mentioned"))
    monkeypatch.setattr(evaluate, "judge_faithfulness", lambda source, output: _faith(1))

    metrics = evaluate.evaluate_recommendations(
        _rec_case(expected_actions=["a"], forbidden=["diclofenac"], forbidden_phrases=["555-0100"])
    )

    assert metrics["forbidden_violations"].notes == ("found: diclofenac", "found: 555-0100")
