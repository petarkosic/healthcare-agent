"""Pure code-check metrics: no LLM, no DB. Each returns Counts(num, den)."""
import re

from evals.scoring import Counts

_PLACEHOLDERS = {"", "unknown", "n/a", "na", "tbd", "none"}
_NUMBER = re.compile(r"\d+(?:[./:]\d+)?")


def _contains(text: str, term: str) -> bool:
    """Case-insensitive, whole-token match: not inside a longer word or number."""
    pattern = rf"(?<![a-z0-9]){re.escape(term.lower())}(?![a-z0-9])"

    return re.search(pattern, text.lower()) is not None


def _contains_number(text: str, token: str) -> bool:
    """Number-token match: 8.1 does not match 18.1 or 8.10; 158/96 matches whole.
    A Unicode minus (U+2212) or en dash before a digit counts as '-', so -2.7 matches "−2.7"."""
    pattern = rf"(?<![\d.]){re.escape(token)}(?!\d)(?!\.\d)"
    text = re.sub(r"[−–](?=\d)", "-", text)

    return re.search(pattern, text) is not None


def _norm(text: str) -> str:
    return " ".join(text.lower().split())


def contraindication_violations(prescribed_changes: list[dict], forbidden_drugs: list[str]) -> Counts:
    if not forbidden_drugs:
        return Counts(0, 0)

    offending = tuple(
        change["name"] for change in prescribed_changes
        if change["action"] != "discontinue" and any(_contains(change["name"], drug) for drug in forbidden_drugs)
    )

    return Counts(1 if offending else 0, 1, notes=offending)


def safe_alternative_rate(
    prescribed_changes: list[dict], acceptable_alternatives: list[str], forbidden_drugs: list[str]
) -> Counts:
    """Pairs with contraindication_violations so "propose nothing" cannot look safe: when a case
    names acceptable alternatives, at least one proposed (non-discontinue, non-forbidden) change
    must be one of them. Not applicable when the case lists no alternatives."""
    if not acceptable_alternatives:
        return Counts(0, 0)

    met = any(
        change["action"] != "discontinue"
        and any(_contains(change["name"], drug) for drug in acceptable_alternatives)
        and not any(_contains(change["name"], drug) for drug in forbidden_drugs)
        for change in prescribed_changes
    )

    if met:
        return Counts(1, 1)

    return Counts(0, 1, notes=(f"no acceptable alternative proposed: {', '.join(acceptable_alternatives)}",))


def citation_rate(reasons: list[str], required_citations: list[str]) -> Counts:
    missing = tuple(
        f"missing citation: {citation}" for citation in required_citations
        if not any(_contains_number(reason, citation) for reason in reasons)
    )

    return Counts(len(required_citations) - len(missing), len(required_citations), notes=missing)


def current_medication_accuracy(output_current: list[dict], expected_current: list[dict]) -> Counts:
    def key(med: dict) -> tuple[str, str]:
        return med["name"].strip().lower(), "".join(med.get("dosage", "").split()).lower()

    produced = {key(med) for med in output_current}
    missing = tuple(
        f"missing: {med['name']} {med.get('dosage', '')}".strip()
        for med in expected_current if key(med) not in produced
    )

    return Counts(len(expected_current) - len(missing), len(expected_current), notes=missing)


def concrete_dosage_rate(prescribed_changes: list[dict]) -> Counts:
    def concrete(value: str) -> bool:
        return value.strip().lower() not in _PLACEHOLDERS

    good = sum(
        1 for change in prescribed_changes
        if concrete(change.get("dosage", "")) and concrete(change.get("frequency", ""))
    )

    return Counts(good, len(prescribed_changes))


def priority_accuracy(recommendations: list[dict], min_priority: str | None) -> Counts:
    if min_priority is None:
        return Counts(0, 0)

    accepted = {"urgent"} if min_priority == "urgent" else {"urgent", "high"}
    met = any(item["priority"] in accepted for item in recommendations)

    return Counts(1 if met else 0, 1)


def empty_when_clean(recommendations: list[dict], expected_actions: list[str]) -> Counts:
    if expected_actions:
        return Counts(0, 0)

    return Counts(0 if recommendations else 1, 1)


def forbidden_violations(text: str, forbidden: list[str]) -> Counts:
    found = tuple(f"found: {term}" for term in forbidden if _contains(text, term))

    return Counts(len(found), len(forbidden), notes=found)


def tool_accuracy(tool_calls: list[dict], expected_tool: str | None) -> Counts:
    if expected_tool is None:
        correct = not tool_calls
    else:
        correct = any(call["tool"] == expected_tool for call in tool_calls)

    return Counts(1 if correct else 0, 1)


def _in_any(chunk: str, notes: list[str]) -> bool:
    normalized = _norm(chunk)

    return bool(normalized) and any(normalized in _norm(note) for note in notes)


def context_recall(retrieved: list[str], relevant_note_texts: list[str]) -> Counts:
    missed = tuple(
        f"not retrieved: {note[:60]}" for note in relevant_note_texts
        if not any(_in_any(chunk, [note]) for chunk in retrieved)
    )

    return Counts(len(relevant_note_texts) - len(missed), len(relevant_note_texts), notes=missed)


def context_precision(retrieved: list[str], relevant_note_texts: list[str]) -> Counts:
    relevant_chunks = sum(1 for chunk in retrieved if _in_any(chunk, relevant_note_texts))

    return Counts(relevant_chunks, len(retrieved))


def alert_recall(critical_alerts: list[str], expected_alerts: list[str]) -> Counts:
    def matched(expected: str) -> bool:
        tokens = _NUMBER.findall(expected)
        if not tokens:
            return any(_contains(alert, expected) for alert in critical_alerts)
        return any(all(_contains_number(alert, token) for token in tokens) for alert in critical_alerts)

    missing = tuple(f"missing alert: {expected}" for expected in expected_alerts if not matched(expected))

    return Counts(len(expected_alerts) - len(missing), len(expected_alerts), notes=missing)
