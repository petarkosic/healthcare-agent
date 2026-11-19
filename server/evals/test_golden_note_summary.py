import re
from pathlib import Path

import pytest

from evals.golden import load_golden
from evals.metrics import _contains_number

CASES = load_golden("note_summary")
IDS = [c["case_id"] for c in CASES]
SEED_FILE = Path(__file__).parent.parent / "scripts" / "seed_demo_data.py"


def _squash(text: str) -> str:
    return " ".join(text.split())


def _seed_text() -> str:
    raw = SEED_FILE.read_text(encoding="utf-8")

    return _squash(raw.replace("\\n", "\n").replace("''", "'"))


def test_note_summary_golden_loads_twenty_five_cases():
    assert len(CASES) == 25
    assert sum(1 for c in CASES if c["split"] == "test") == 8
    assert sum(1 for c in CASES if "seed_chief_complaint" in c) == 18


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_key_fact_count_between_three_and_six(case):
    assert 3 <= len(case["key_facts"]) <= 6, case["case_id"]


@pytest.mark.parametrize(
    "case", [c for c in CASES if "seed_chief_complaint" in c],
    ids=[c["case_id"] for c in CASES if "seed_chief_complaint" in c],
)
def test_seed_notes_match_seed_file_verbatim(case):
    assert _squash(case["note_text"]) in _seed_text(), (
        f"{case['case_id']}: note_text is not verbatim from scripts/seed_demo_data.py"
    )


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_exact_values_in_key_facts_appear_in_note_text(case):
    for fact in case["key_facts"]:
        for token in re.findall(r"\d+(?:[./]\d+)?", fact):
            assert _contains_number(case["note_text"], token), (
                f"{case['case_id']}: value {token!r} from key fact {fact!r} is not in note_text"
            )
