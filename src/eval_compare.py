"""Compare two or more `src.answer_eval --out` runs: accuracy, model calls and time per step (CSS-99, CSS-101).

    ANSWER_SKIP_EXTRACTOR=0 uv run python -m src.answer_eval --out results/skip-off.json
    ANSWER_SKIP_EXTRACTOR=1 uv run python -m src.answer_eval --out results/skip-on.json
    uv run python -m src.eval_compare results/skip-off.json results/skip-on.json

The first file is the baseline. Prints one summary row per run (T1-T10, text set, 8B and 70B calls,
70B call and total time, empty 70B replies such as a JSON cut off by max_tokens), then every case
whose result differs from the baseline. Paste the output into docs/eval.md and the PR.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import median
from typing import Any


def load(path: Path) -> dict[str, dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {c["id"]: c for c in data.get("cases") or []}


def _steps(case: dict, name: str) -> list[dict]:
    return [t for t in case.get("timings") or [] if t.get("step") == name]


def _med_max(values: list[float]) -> str:
    return f"{median(values):.1f} / {max(values):.1f}" if values else "-"


def summary_row(name: str, cases: dict[str, dict]) -> list[str]:
    official = [c for c in cases.values() if c.get("set") == "official"]
    synthetic = [c for c in cases.values() if c.get("set") == "synthetic"]
    calls70 = [t for c in cases.values() for t in _steps(c, "70b")]
    calls8 = [t for c in cases.values() for t in _steps(c, "8b")]
    second = sum(len(_steps(c, "70b")) > 1 for c in cases.values())
    empty = sum(bool(t.get("empty")) for t in calls70)
    totals = [c["seconds"] for c in cases.values() if c.get("seconds") is not None]
    return [
        name,
        f"{sum(c['passed'] for c in official)}/{len(official)}",
        f"{sum(c['passed'] for c in synthetic)}/{len(synthetic)}",
        str(len(calls8)),
        f"{len(calls70)} ({second} cases with 2)",
        _med_max([t["s"] for t in calls70]),
        _med_max(totals),
        str(empty),
    ]


def summary(runs: list[tuple[str, dict[str, dict]]]) -> str:
    head = ["Run", "T1–T10", "Text set", "8B calls", "70B calls", "70B s median / max", "Total s median / max",
            "Empty 70B replies"]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    lines += ["| " + " | ".join(summary_row(name, cases)) + " |" for name, cases in runs]
    return "\n".join(lines)


def _brief(case: dict | None) -> dict[str, Any]:
    if case is None:
        return {"passed": None, "behaviour": None, "8b": None}
    return {"passed": case.get("passed"), "behaviour": case.get("behaviour"), "8b": len(_steps(case, "8b"))}


def differences(base: dict[str, dict], other: dict[str, dict]) -> list[str]:
    """One line per case whose pass, behaviour or 8B use differs from the baseline."""
    lines = []
    for case_id in sorted(set(base) | set(other), key=lambda i: (not i.startswith("T"), len(i), i)):
        a, b = _brief(base.get(case_id)), _brief(other.get(case_id))
        if a == b:
            continue
        parts = []
        if a["passed"] != b["passed"]:
            parts.append(f"{'ok' if a['passed'] else 'FAIL'} -> {'ok' if b['passed'] else 'FAIL'}")
        if a["behaviour"] != b["behaviour"]:
            parts.append(f"behaviour {a['behaviour']} -> {b['behaviour']}")
        if a["8b"] != b["8b"]:
            parts.append(f"8B calls {a['8b']} -> {b['8b']}")
        reasons = (other.get(case_id) or {}).get("text_failures") or []
        if b["passed"] is False and reasons:
            parts.append("; ".join(reasons)[:160])
        lines.append(f"- {case_id}: " + ", ".join(parts))
    return lines


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("runs", nargs="+", type=Path, help="answer_eval --out files; the first is the baseline")
    args = parser.parse_args(argv)
    runs = [(path.stem, load(path)) for path in args.runs]
    print(summary(runs))
    base_name, base = runs[0]
    for name, cases in runs[1:]:
        diff = differences(base, cases)
        print(f"\n### {name} vs {base_name}: {len(diff)} case(s) differ\n")
        print("\n".join(diff) if diff else "No case differs.")


if __name__ == "__main__":
    main()
