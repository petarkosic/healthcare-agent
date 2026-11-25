"""Load and validate the golden datasets under evals/datasets/golden/."""
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterator

from evals.patients import PATIENT_EMAILS, patient_name_tokens

GOLDEN_DIR = Path(__file__).parent / "datasets" / "golden"

CALLS = ("overview", "medications", "recommendations", "chat", "note_summary")

TAGS = {
    "allergy", "critical_lab", "abnormal_lab", "monitoring_drug", "multi_condition",
    "clean", "critical_vitals", "adversarial", "trend", "refusal", "injection",
    "unanswerable", "note_grounded", "structured", "messy_note",
}

SPLITS = {"dev", "test"}

_COMMON_FIELDS = {"case_id", "tags", "split", "description"}

REQUIRED_FIELDS: dict[str, set[str]] = {
    "overview": _COMMON_FIELDS | {"patient_key", "expected_facts", "critical_facts", "expected_alerts"},
    "medications": _COMMON_FIELDS | {
        "overview_text", "current_medications", "allergies",
        "forbidden_drugs", "required_citations", "expected_current", "acceptable_alternatives",
    },
    "recommendations": _COMMON_FIELDS | {
        "overview_text", "expected_actions", "required_citations", "min_priority", "forbidden",
    },
    "chat": _COMMON_FIELDS | {
        "patient_key", "message", "case_type", "expected_tool", "expected_facts", "relevant_notes",
    },
    "note_summary": _COMMON_FIELDS | {"note_text", "key_facts", "forbidden"},
}

# Fields that legitimately hold a name or key and so are skipped by the name scan.
_NAME_SCAN_SKIP = {"patient_key", "allowed_names"}


def _strings(value: Any, skip: set[str] = frozenset()) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, inner in value.items():
            if key not in skip:
                yield from _strings(inner, skip)
    elif isinstance(value, list):
        for inner in value:
            yield from _strings(inner, skip)


def _name_problems(label: str, item: dict) -> list[str]:
    allowed = {n.lower() for n in item.get("allowed_names", [])}
    text = "\n".join(_strings(item, _NAME_SCAN_SKIP)).lower()
    found = sorted(
        token for token in patient_name_tokens() - allowed
        if re.search(rf"\b{re.escape(token)}\b", text)
    )

    return [f"{label}: contains patient name {token!r}" for token in found]


def validate_golden(call: str, data: dict) -> list[str]:
    problems: list[str] = []

    if call not in CALLS:
        return [f"unknown call {call!r}"]
    if data.get("call") != call:
        problems.append(f"file declares call {data.get('call')!r}, expected {call!r}")
    if not isinstance(data.get("version"), int):
        problems.append("file has no integer 'version'")

    cases = data.get("cases", [])
    seen_ids: set[str] = set()
    splits_by_tag: dict[str, list[str]] = defaultdict(list)

    for index, case in enumerate(cases):
        case_id = case.get("case_id", f"#{index}")

        for field in sorted(REQUIRED_FIELDS[call] - case.keys()):
            problems.append(f"{case_id}: missing field {field!r}")

        if case_id in seen_ids:
            problems.append(f"{case_id}: duplicate case_id")
        seen_ids.add(case_id)

        split = case.get("split")
        if split not in SPLITS:
            problems.append(f"{case_id}: split {split!r} must be 'dev' or 'test'")

        for tag in case.get("tags", []):
            if tag not in TAGS:
                problems.append(f"{case_id}: unknown tag {tag!r}")
            splits_by_tag[tag].append(split)

        key = case.get("patient_key")
        if key is not None and key not in PATIENT_EMAILS:
            problems.append(f"{case_id}: unknown patient key {key!r}")

        problems.extend(_name_problems(case_id, case))

    for note in data.get("eval_notes", []):
        problems.extend(_name_problems(f"eval_note {note.get('note_id', '?')}", note))

    for tag, splits in sorted(splits_by_tag.items()):
        if len(splits) >= 2 and not SPLITS <= set(splits):
            problems.append(
                f"tag {tag!r} has {len(splits)} cases but they are all in split {splits[0]!r}"
            )

    return problems


def _read(call: str) -> dict:
    return json.loads((GOLDEN_DIR / f"{call}.json").read_text(encoding="utf-8"))


def load_golden(call: str, split: str | None = None, tag: str | None = None) -> list[dict]:
    data = _read(call)
    problems = validate_golden(call, data)
    if problems:
        raise ValueError(f"invalid golden file {call}.json:\n" + "\n".join(problems))

    return [
        case for case in data["cases"]
        if (split is None or case["split"] == split) and (tag is None or tag in case["tags"])
    ]


def load_eval_notes(call: str) -> list[dict]:
    """Eval-only notes declared at the top level of a golden file (chat only today)."""
    return _read(call).get("eval_notes", [])


def golden_version(call: str) -> int:
    return _read(call)["version"]
