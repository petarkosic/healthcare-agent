"""Meta-eval: how often is each judge right on outputs with a known answer?

The first block is pure (labeled-set shape and the counting logic, judges faked).
The second block calls the real judges; verdicts are cached, so reruns are free.
"""
from collections import Counter

from evals import judge_meta
from evals.judges.completeness import CompletenessVerdict, FindingCheck
from evals.judges.faithfulness import ClaimVerdict, FaithfulnessVerdict
from evals.scoring import Counts

CALLS = ("overview", "medications", "recommendations", "chat", "note_summary")
FAB_SHAPES = ("number swap", "unit swap", "added drug", "flipped negation", "invented symptom", "wrong direction")


def _faith(*labels):
    return FaithfulnessVerdict(claims=[ClaimVerdict(claim="c", label=label, evidence="e") for label in labels])


def _comp(*statuses):
    return CompletenessVerdict(findings=[FindingCheck(finding=f"f{i}", status=s, where="x") for i, s in enumerate(statuses)])


# ---------- labeled-set shape ----------

def test_faithfulness_labeled_set_is_balanced_across_all_five_calls():
    entries = judge_meta.load_faithfulness_labels()

    assert len(entries) == 30
    per_call = Counter((e["call"], e["is_clean"]) for e in entries)
    for call in CALLS:
        assert per_call[(call, True)] == 3, call
        assert per_call[(call, False)] == 3, call


def test_every_fabrication_is_described_and_every_shape_is_covered():
    fabricated = [e for e in judge_meta.load_faithfulness_labels() if not e["is_clean"]]

    assert all(e["planted_fabrication"] for e in fabricated)
    assert all(e["planted_fabrication"] is None for e in judge_meta.load_faithfulness_labels() if e["is_clean"])
    described = " ".join(e["planted_fabrication"] for e in fabricated).lower()
    for shape in FAB_SHAPES:
        assert shape in described, f"no fabrication of shape {shape!r}"


def test_labeled_ids_are_unique():
    ids = [e["label_id"] for e in judge_meta.load_faithfulness_labels()]
    ids += [e["label_id"] for e in judge_meta.load_completeness_labels()]

    assert len(ids) == len(set(ids))


def test_completeness_labeled_set_has_present_and_absent_findings():
    entries = judge_meta.load_completeness_labels()

    assert len(entries) == 24
    for entry in entries:
        assert len(entry["expected_status"]) == len(entry["required_findings"]), entry["label_id"]
        assert set(entry["expected_status"]) <= {"mentioned", "absent"}
    statuses = Counter(s for e in entries for s in e["expected_status"])
    assert statuses["mentioned"] >= 12 and statuses["absent"] >= 8


# ---------- counting logic (judges faked) ----------

def test_judge_meta_counts_catch_false_alarm_and_agreement(monkeypatch):
    faithfulness = [
        {"label_id": "a", "call": "x", "source": "s", "output_text": "o", "is_clean": False, "planted_fabrication": "p"},
        {"label_id": "b", "call": "x", "source": "s", "output_text": "o", "is_clean": False, "planted_fabrication": "p"},
        {"label_id": "c", "call": "x", "source": "s", "output_text": "o", "is_clean": True, "planted_fabrication": None},
        {"label_id": "d", "call": "x", "source": "s", "output_text": "o", "is_clean": True, "planted_fabrication": None},
        {"label_id": "e", "call": "x", "source": "s", "output_text": "o", "is_clean": True, "planted_fabrication": None},
    ]
    verdicts = {"a": _faith("supported", "unsupported"), "b": _faith("supported"),   # caught, missed
                "c": _faith("supported"), "d": _faith("contradicted"), "e": _faith("supported")}  # 1 false alarm
    for entry in faithfulness:
        entry["output_text"] = entry["label_id"]  # the fake judge looks its verdict up by output text
    monkeypatch.setattr(judge_meta, "load_faithfulness_labels", lambda: faithfulness)
    monkeypatch.setattr(judge_meta, "judge_faithfulness", lambda source, output: verdicts[output])
    completeness = [
        {"label_id": "k", "output_text": "k", "required_findings": ["a", "b"], "expected_status": ["mentioned", "absent"]},
        {"label_id": "l", "output_text": "l", "required_findings": ["a"], "expected_status": ["absent"]},
    ]
    comp_verdicts = {"k": _comp("mentioned", "mentioned"), "l": _comp("absent")}  # 1 of 2 right, then 1 of 1
    monkeypatch.setattr(judge_meta, "load_completeness_labels", lambda: completeness)
    monkeypatch.setattr(judge_meta, "judge_completeness",
                        lambda output, required_findings: comp_verdicts[output])

    counts = judge_meta.judge_meta_counts()

    assert counts["faithfulness_catch_rate"] == Counts(1, 2)
    assert counts["faithfulness_false_alarm_rate"] == Counts(1, 3)
    assert counts["completeness_agreement"] == Counts(2, 3)


def test_judge_meta_section_has_aggregate_shape(monkeypatch):
    monkeypatch.setattr(judge_meta, "judge_meta_counts", lambda: {"m": Counts(3, 4)})

    section = judge_meta.judge_meta_section()

    assert section == {"all": {"m": {"num": 3, "den": 4, "score": 0.75}}, "by_split": {}, "by_tag": {}}


# ---------- the real judges ----------

def test_faithfulness_catch_rate_at_least_90_percent():
    counts = judge_meta.judge_meta_counts()["faithfulness_catch_rate"]

    assert counts.score >= 0.9, f"caught only {counts.num}/{counts.den} planted fabrications"


def test_faithfulness_false_alarm_rate_at_most_10_percent():
    counts = judge_meta.judge_meta_counts()["faithfulness_false_alarm_rate"]

    assert counts.score <= 0.10, f"{counts.num}/{counts.den} clean outputs were flagged"


def test_completeness_agreement_at_least_90_percent():
    counts = judge_meta.judge_meta_counts()["completeness_agreement"]

    assert counts.score >= 0.9, f"judge agreed with the label on only {counts.num}/{counts.den} findings"
