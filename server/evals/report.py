"""Run the golden-set evals and report scores.

    uv run python -m evals.report [--call NAME ...] [--split dev|test] [--live] [--details]
                                  [--save-baseline] [--baseline PATH]

Writes evals/reports/<date>_<sha>.json (sha from $GIT_SHA if set, else `git`; pass
-e GIT_SHA=$(git rev-parse --short HEAD) when running in a container without git) and prints a markdown table.
"""
import argparse
import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

from evals.scoring import LOWER_IS_BETTER

REPORTS_DIR = Path(__file__).parent / "reports"
BASELINE_NAME = "baseline_v1.json"

CALL_NAMES = {
    "overview": "Overview",
    "medications": "Medications",
    "recommendations": "Recommendations",
    "chat": "Chat (RAG)",
    "note_summary": "Note summary",
    "judge": "Judge",
}


def _git_sha() -> str:
    """GIT_SHA env var wins (the Docker eval container has no git); then `git`; then "unknown"."""
    from_env = os.environ.get("GIT_SHA", "").strip()
    if from_env:
        return from_env

    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, check=True, cwd=Path(__file__).parent,
        )
        return out.stdout.strip() or "unknown"
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _section(call: str, split: str | None, force_live: bool) -> tuple[dict, list]:
    """One call's (aggregate, per-case results). "judge" is the meta-eval of the judges,
    not a golden set, so it has no per-case results."""
    if call == "judge":
        from evals.judge_meta import judge_meta_section
        return judge_meta_section(), []

    from evals.evaluate import run_call
    from evals.scoring import aggregate
    results = run_call(call, split=split, force_live=force_live)

    return aggregate(results), results


def serialize_cases(results: list) -> list[dict]:
    """Per-case numbers for the saved report; `notes` (what failed) only where there are some."""
    cases = []
    for result in results:
        metrics = {}
        for name, counts in result["metrics"].items():
            entry = {"num": counts.num, "den": counts.den}
            if counts.notes:
                entry["notes"] = list(counts.notes)
            metrics[name] = entry
        cases.append({"case_id": result["case_id"], "split": result["split"], "tags": result["tags"], "metrics": metrics})

    return cases


def render_misses(report: dict) -> str:
    """Human-readable list of every case/metric that has notes (missed facts, flagged claims...)."""
    blocks = []
    for call, cases in report.get("cases", {}).items():
        lines = []
        for case in cases:
            case_lines = []
            for name, entry in case["metrics"].items():
                if entry.get("notes"):
                    case_lines.append(f"  {name} {entry['num']}/{entry['den']}")
                    case_lines.extend(f"    - {note}" for note in entry["notes"])
            if case_lines:
                lines.append(f"{case['case_id']} [{case['split']}]")
                lines.extend(case_lines)
        if lines:
            blocks.append(f"## {call}\n" + "\n".join(lines))

    return "\n\n".join(blocks) if blocks else "No misses recorded."


def build_report(calls: list[str], split: str | None, force_live: bool, details: bool = False) -> dict:
    """Run every evaluator and aggregate. Opens the DB pool and the eval-only rows itself
    (pytest's fixtures do not run here)."""
    from db.database import db_manager
    from evals.eval_data import eval_data_session
    from evals.golden import golden_version
    from evals.judges.base import JUDGE_MODEL
    from utils import LLM_MODEL_NAME

    calls_out: dict = {}
    cases_out: dict = {}

    db_manager.open()
    try:
        with eval_data_session():
            for call in calls:
                calls_out[call], results = _section(call, split, force_live)
                if details and results:
                    cases_out[call] = serialize_cases(results)
    finally:
        db_manager.close()

    report = {
        "date": date.today().isoformat(),
        "git_sha": _git_sha(),
        "model": LLM_MODEL_NAME,
        "judge_model": JUDGE_MODEL,
        "dataset_versions": {call: golden_version(call) for call in calls if call != "judge"},
        "split": split,
        "calls": calls_out,
    }
    if details:
        report["cases"] = cases_out

    return report


def _score(leaf: dict | None) -> str:
    if leaf is None or leaf["score"] is None:
        return "n/a"
    return f"{leaf['score']:.2f}"


def _delta(current: dict, baseline: dict | None) -> str:
    if baseline is None or current["score"] is None or baseline["score"] is None:
        return "n/a"
    return f"{current['score'] - baseline['score']:+.2f}"


def render_table(report: dict, baseline: dict | None) -> str:
    if baseline is None:
        lines = ["| Call | Metric | Score | n |", "|---|---|---|---|"]
    else:
        lines = ["| Call | Metric | Baseline | Current | Δ | n |", "|---|---|---|---|---|---|"]

    for call, aggregated in report["calls"].items():
        base_metrics = (baseline or {}).get("calls", {}).get(call, {}).get("all", {})
        name = CALL_NAMES.get(call, call)
        for metric, leaf in sorted(aggregated["all"].items()):
            label = f"{metric} ↓" if metric in LOWER_IS_BETTER else metric
            if baseline is None:
                lines.append(f"| {name} | {label} | {_score(leaf)} | {leaf['den']} |")
            else:
                base = base_metrics.get(metric)
                lines.append(
                    f"| {name} | {label} | {_score(base)} | {_score(leaf)} | {_delta(leaf, base)} | {leaf['den']} |"
                )

    return "\n".join(lines)


def save_report(report: dict, reports_dir: Path, save_baseline: bool = False) -> Path:
    baseline_path = reports_dir / BASELINE_NAME
    if save_baseline and baseline_path.exists():
        raise FileExistsError(f"{baseline_path} already exists; refusing to overwrite the baseline")

    reports_dir.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(report, indent=2, sort_keys=True) + "\n"
    path = reports_dir / f"{report['date']}_{report['git_sha']}.json"
    path.write_text(payload, encoding="utf-8")

    if save_baseline:
        baseline_path.write_text(payload, encoding="utf-8")

    return path


def main(argv: list[str] | None = None) -> int:
    from evals.golden import CALLS

    parser = argparse.ArgumentParser(description="Run golden-set evals and report scores.")
    everything = [*CALLS, "judge"]
    parser.add_argument("--call", action="append", choices=everything, help="call to run (repeatable); default all")
    parser.add_argument("--split", choices=["dev", "test"], help="only this split")
    parser.add_argument("--details", action="store_true", help="save per-case results and print every miss")
    parser.add_argument("--live", action="store_true", help="regenerate fixtures and judge live")
    parser.add_argument("--save-baseline", action="store_true", help=f"also save as {BASELINE_NAME} (never overwrites)")
    parser.add_argument("--baseline", type=Path, help=f"baseline report to compare to (default {BASELINE_NAME})")
    args = parser.parse_args(argv)

    baseline_path = args.baseline or REPORTS_DIR / BASELINE_NAME
    if args.save_baseline and (REPORTS_DIR / BASELINE_NAME).exists():
        print(f"{REPORTS_DIR / BASELINE_NAME} already exists; refusing to overwrite the baseline", file=sys.stderr)
        return 2

    if args.live:
        import os
        os.environ["JUDGE_NO_CACHE"] = "1"

    report = build_report(args.call or everything, args.split, args.live, details=args.details)
    saved = save_report(report, REPORTS_DIR, save_baseline=args.save_baseline)

    baseline = None
    if baseline_path.exists() and not args.save_baseline:
        baseline = json.loads(baseline_path.read_text(encoding="utf-8"))

    print(render_table(report, baseline))
    if args.details:
        print("\n" + render_misses(report))
    print(f"\nreport saved to {saved}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
