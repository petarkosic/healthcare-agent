import json

import pytest

from evals.report import _git_sha, render_table, save_report


def _leaf(num, den):
    return {"num": num, "den": den, "score": None if den == 0 else num / den}


def _report(calls):
    return {
        "date": "2026-11-17", "git_sha": "abc1234", "model": "m", "judge_model": "j",
        "dataset_versions": {}, "split": None,
        "calls": {name: {"all": metrics, "by_split": {}, "by_tag": {}} for name, metrics in calls.items()},
    }


def _cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def test_render_table_without_baseline_has_four_columns():
    table = render_table(_report({"overview": {"completeness": _leaf(9, 10)}}), None)
    header, _separator, row = table.splitlines()[:3]

    assert _cells(header) == ["Call", "Metric", "Score", "n"]
    assert _cells(row) == ["Overview", "completeness", "0.90", "10"]


def test_render_table_with_baseline_shows_delta():
    current = _report({"overview": {"completeness": _leaf(94, 100)}})
    baseline = _report({"overview": {"completeness": _leaf(71, 100)}})

    table = render_table(current, baseline)
    header, _separator, row = table.splitlines()[:3]

    assert _cells(header) == ["Call", "Metric", "Baseline", "Current", "Δ", "n"]
    assert _cells(row) == ["Overview", "completeness", "0.71", "0.94", "+0.23", "100"]


def test_render_table_negative_delta_has_sign():
    current = _report({"chat": {"context_recall": _leaf(50, 100)}})
    baseline = _report({"chat": {"context_recall": _leaf(60, 100)}})

    row = render_table(current, baseline).splitlines()[2]

    assert _cells(row)[4] == "-0.10"


def test_render_table_none_score_renders_na():
    table = render_table(_report({"chat": {"context_precision": _leaf(0, 0)}}), None)

    assert _cells(table.splitlines()[2])[2] == "n/a"


def test_render_table_missing_baseline_metric_renders_na_delta():
    current = _report({"chat": {"new_metric": _leaf(1, 2)}})
    baseline = _report({"chat": {}})

    row = render_table(current, baseline).splitlines()[2]

    assert _cells(row)[2:5] == ["n/a", "0.50", "n/a"]


def test_render_table_marks_lower_is_better():
    table = render_table(_report({"medications": {"contraindication_violations": _leaf(0, 25)}}), None)

    assert "contraindication_violations ↓" in table.splitlines()[2]


def test_render_table_lists_each_call_with_readable_name():
    table = render_table(_report({"note_summary": {"a": _leaf(1, 1)}, "chat": {"b": _leaf(1, 1)}}), None)

    assert "Note summary" in table
    assert "Chat (RAG)" in table


def test_save_report_writes_dated_file(tmp_path):
    path = save_report(_report({}), tmp_path)

    assert path.name == "2026-11-17_abc1234.json"
    assert json.loads(path.read_text(encoding="utf-8"))["git_sha"] == "abc1234"


def test_save_baseline_writes_baseline_file(tmp_path):
    save_report(_report({}), tmp_path, save_baseline=True)

    assert (tmp_path / "baseline_v1.json").exists()


def test_save_baseline_refuses_overwrite(tmp_path):
    (tmp_path / "baseline_v1.json").write_text("{}", encoding="utf-8")

    with pytest.raises(FileExistsError):
        save_report(_report({}), tmp_path, save_baseline=True)

    assert (tmp_path / "baseline_v1.json").read_text(encoding="utf-8") == "{}"
    assert not list(tmp_path.glob("2026-*"))  # nothing else written either


def _results():
    from evals.scoring import Counts
    return [
        {"case_id": "note-001", "split": "dev", "tags": ["clean"],
         "metrics": {"key_fact_recall": Counts(2, 3, notes=("absent: recheck in 3 months",)),
                     "faithfulness": Counts(4, 4)}},
        {"case_id": "note-002", "split": "test", "tags": ["messy_note"],
         "metrics": {"key_fact_recall": Counts(3, 3)}},
    ]


def test_serialize_cases_keeps_numbers_and_only_non_empty_notes():
    from evals.report import serialize_cases

    cases = serialize_cases(_results())

    assert cases[0] == {
        "case_id": "note-001", "split": "dev", "tags": ["clean"],
        "metrics": {
            "key_fact_recall": {"num": 2, "den": 3, "notes": ["absent: recheck in 3 months"]},
            "faithfulness": {"num": 4, "den": 4},
        },
    }
    assert cases[1]["metrics"] == {"key_fact_recall": {"num": 3, "den": 3}}


def test_render_misses_lists_only_cases_with_notes():
    from evals.report import render_misses, serialize_cases

    text = render_misses({"cases": {"note_summary": serialize_cases(_results())}})

    assert "note_summary" in text
    assert "note-001" in text
    assert "key_fact_recall 2/3" in text
    assert "absent: recheck in 3 months" in text
    assert "note-002" not in text
    assert "faithfulness" not in text


def test_render_misses_says_so_when_there_are_none():
    from evals.report import render_misses

    assert render_misses({"cases": {"chat": []}}) == "No misses recorded."


# ---------- git sha ----------

def test_git_sha_prefers_env_var(monkeypatch):
    monkeypatch.setenv("GIT_SHA", "deadbee")

    assert _git_sha() == "deadbee"


def test_git_sha_falls_back_to_git_then_unknown(monkeypatch):
    monkeypatch.delenv("GIT_SHA", raising=False)
    monkeypatch.setattr("evals.report.subprocess.run", lambda *a, **k: (_ for _ in ()).throw(OSError()))

    assert _git_sha() == "unknown"

