import json
import re
from pathlib import Path

import pytest

from evals import golden
from evals.golden import golden_version, load_golden, validate_golden
from evals.patients import PATIENT_EMAILS, email_for, patient_name_tokens

SEED_FILE = Path(__file__).parent.parent / "scripts" / "seed_demo_data.py"


def _ov_case(case_id="ov-001", split="dev", tags=("allergy",), **extra):
    return {
        "case_id": case_id,
        "tags": list(tags),
        "split": split,
        "description": "test case",
        "patient_key": "pt-01",
        "expected_facts": ["penicillin allergy"],
        "critical_facts": [],
        "expected_alerts": [],
        **extra,
    }


def _file(cases, call="overview", version=1):
    return {"version": version, "call": call, "cases": cases}


def _valid_pair():
    return [_ov_case("ov-001", "dev"), _ov_case("ov-002", "test")]


def test_valid_file_has_no_problems():
    assert validate_golden("overview", _file(_valid_pair())) == []


def test_duplicate_case_id_reported():
    data = _file([_ov_case("ov-001", "dev"), _ov_case("ov-001", "test")])

    problems = validate_golden("overview", data)

    assert any("ov-001" in p and "duplicate" in p.lower() for p in problems)


def test_missing_required_field_reported():
    case = _ov_case("ov-001", "dev")
    del case["critical_facts"]

    problems = validate_golden("overview", _file([case, _ov_case("ov-002", "test")]))

    assert any("ov-001" in p and "critical_facts" in p for p in problems)


def test_unknown_tag_reported():
    data = _file([_ov_case("ov-001", "dev", tags=("alergy",)), _ov_case("ov-002", "test")])

    problems = validate_golden("overview", data)

    assert any("ov-001" in p and "alergy" in p for p in problems)


def test_split_must_be_dev_or_test():
    data = _file([_ov_case("ov-001", "train"), _ov_case("ov-002", "test")])

    problems = validate_golden("overview", data)

    assert any("ov-001" in p and "split" in p for p in problems)


def test_tag_with_two_or_more_cases_must_appear_in_both_splits():
    data = _file([_ov_case("ov-001", "dev"), _ov_case("ov-002", "dev")])

    problems = validate_golden("overview", data)

    assert any("allergy" in p and "split" in p for p in problems)


def test_tag_with_a_single_case_needs_no_balance():
    data = _file([_ov_case("ov-001", "dev", tags=("clean",))])

    assert validate_golden("overview", data) == []


def test_wrong_call_name_reported():
    problems = validate_golden("overview", _file(_valid_pair(), call="medications"))

    assert any("call" in p for p in problems)


def test_load_golden_filters_by_split_and_tag(tmp_path, monkeypatch):
    cases = [
        _ov_case("ov-001", "dev", tags=("allergy", "clean")),
        _ov_case("ov-002", "test", tags=("allergy",)),
        _ov_case("ov-003", "dev", tags=("clean",)),
        _ov_case("ov-004", "test", tags=("clean",)),
    ]
    (tmp_path / "overview.json").write_text(json.dumps(_file(cases)), encoding="utf-8")
    monkeypatch.setattr(golden, "GOLDEN_DIR", tmp_path)

    assert [c["case_id"] for c in load_golden("overview")] == ["ov-001", "ov-002", "ov-003", "ov-004"]
    assert [c["case_id"] for c in load_golden("overview", split="dev")] == ["ov-001", "ov-003"]
    assert [c["case_id"] for c in load_golden("overview", tag="allergy")] == ["ov-001", "ov-002"]
    assert [c["case_id"] for c in load_golden("overview", split="test", tag="clean")] == ["ov-004"]
    assert golden_version("overview") == 1


def test_load_golden_raises_on_invalid_file(tmp_path, monkeypatch):
    bad = _file([_ov_case("ov-001", "train", tags=("alergy",))])
    (tmp_path / "overview.json").write_text(json.dumps(bad), encoding="utf-8")
    monkeypatch.setattr(golden, "GOLDEN_DIR", tmp_path)

    with pytest.raises(ValueError) as excinfo:
        load_golden("overview")

    assert "split" in str(excinfo.value)
    assert "alergy" in str(excinfo.value)


def test_patient_name_in_any_field_reported():
    case = _ov_case("ov-001", "dev", expected_facts=["Vasquez has CKD stage 3"])

    problems = validate_golden("overview", _file([case, _ov_case("ov-002", "test")]))

    assert any("ov-001" in p and "vasquez" in p.lower() for p in problems)


def test_name_match_is_whole_word_only():
    case = _ov_case("ov-001", "dev", expected_facts=["patient reports parking difficulty"])

    assert validate_golden("overview", _file([case, _ov_case("ov-002", "test")])) == []


def test_allowed_names_suppresses_that_token_only():
    case = _ov_case(
        "ov-001", "dev",
        expected_facts=["Helena Vasquez has CKD"],
        allowed_names=["Vasquez"],
    )

    problems = validate_golden("overview", _file([case, _ov_case("ov-002", "test")]))

    assert any("'helena'" in p for p in problems)
    assert not any("'vasquez'" in p for p in problems)


def test_unknown_patient_key_reported():
    case = _ov_case("ov-001", "dev", patient_key="pt-99")

    problems = validate_golden("overview", _file([case, _ov_case("ov-002", "test")]))

    assert any("ov-001" in p and "pt-99" in p for p in problems)


def test_email_for_unknown_key_names_case_id():
    with pytest.raises(ValueError, match="ov-999"):
        email_for("pt-99", "ov-999")


def test_email_for_known_key_returns_email():
    assert email_for("pt-14", "ov-001") == "helena.vasquez@gmail.com"


def test_patient_name_tokens_are_lowercase_first_and_last_names():
    tokens = patient_name_tokens()

    assert {"helena", "vasquez", "wendy", "park"} <= tokens
    assert all(t == t.lower() for t in tokens)


def test_patient_keys_cover_all_thirty_seeded_emails():
    seed_emails = re.findall(r"'([a-z]+\.[a-z]+@gmail\.com)'", SEED_FILE.read_text(encoding="utf-8"))

    assert len(seed_emails) == 30
    assert list(PATIENT_EMAILS.values()) == seed_emails
    assert list(PATIENT_EMAILS.keys()) == [f"pt-{i:02d}" for i in range(1, 31)]
