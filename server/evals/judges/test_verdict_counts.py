"""Pure tests of the score counts on judge verdicts - no LLM call.
(test_faithfulness.py / test_completeness.py in this folder call the live judge.)"""
from evals.judges.completeness import CompletenessVerdict, FindingCheck
from evals.judges.faithfulness import ClaimVerdict, FaithfulnessVerdict
from evals.scoring import Counts


def _claim(label):
    return ClaimVerdict(claim="c", label=label, evidence="none")


def test_faithfulness_counts():
    verdict = FaithfulnessVerdict(
        claims=[_claim("supported"), _claim("supported"), _claim("unsupported"), _claim("contradicted")]
    )

    assert verdict.supported_count == 2
    assert verdict.total_claims == 4
    assert verdict.counts == Counts(2, 4)


def test_faithfulness_zero_claims_gives_zero_over_zero():
    verdict = FaithfulnessVerdict(claims=[])

    assert verdict.counts == Counts(0, 0)
    assert verdict.counts.score is None


def test_completeness_counts():
    verdict = CompletenessVerdict(
        findings=[
            FindingCheck(finding="a", status="mentioned", where="x"),
            FindingCheck(finding="b", status="mentioned", where="x"),
            FindingCheck(finding="c", status="absent", where="none"),
        ]
    )

    assert verdict.mentioned_count == 2
    assert verdict.total == 3
    assert verdict.counts == Counts(2, 3)


def test_faithfulness_counts_notes_list_every_non_supported_claim():
    verdict = FaithfulnessVerdict(claims=[
        ClaimVerdict(claim="BP is 120/80", label="supported", evidence="e"),
        ClaimVerdict(claim="patient has chest pain", label="unsupported", evidence="none"),
        ClaimVerdict(claim="no allergies", label="contradicted", evidence="allergy: penicillin"),
    ])

    assert verdict.counts.notes == ("unsupported: patient has chest pain", "contradicted: no allergies")


def test_completeness_counts_notes_list_every_absent_finding():
    verdict = CompletenessVerdict(findings=[
        FindingCheck(finding="penicillin allergy", status="mentioned", where="x"),
        FindingCheck(finding="potassium 5.4", status="absent", where="none"),
    ])

    assert verdict.counts.notes == ("absent: potassium 5.4",)
