"""Run the synthetic edge cases (data/edge_cases.json) through the answer pipeline and report per category.

Scoring is the one of src/answer_eval.py (behaviour, must_include / must_not_include, calculator
amounts, expected sources). On top: a case with `expected_amounts` that is answered without any
calculator output is listed ("no calculation"), and latency is reported per category (median, p95).

    RETRIEVAL=on uv run --group search python scripts/edge_eval.py --out edge.json
    uv run python scripts/edge_eval.py --rescore edge.json          # same records, changed expectations
    ... --category calc_edge   --ids e001,e002   --markdown report.md
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.answer_eval import _history, run, score, timing_report  # noqa: E402

CASES_FILE = Path(__file__).resolve().parents[1] / "data" / "edge_cases.json"


def plain_spaces(value):
    """The 70B writes "10\u202f%" and "CHF\u00a0700"; the patterns expect a normal space."""
    if isinstance(value, str):
        return re.sub("[\u00a0\u2009\u202f]", " ", value)
    if isinstance(value, list):
        return [plain_spaces(v) for v in value]
    if isinstance(value, dict):
        return {k: plain_spaces(v) for k, v in value.items()}
    return value


def p95(values: list[float]) -> float:
    ordered = sorted(values)
    return ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)]


def answer_of(record: dict | None) -> dict:
    return (record or {}).get("answer") or {}


def reasons(s: dict, record: dict | None) -> list[str]:
    out = []
    if not s["behaviour_ok"]:
        out.append(f"behaviour {s['behaviour']}")
    out += s["text_failures"] + s["amount_failures"]
    if not s["source_ok"]:
        out.append("no expected source cited")
    if s.get("no_calculation"):
        out.append("no calculation")
    attempts = [f"{c['id']}: {c['detail']}" for a in answer_of(record).get("failed_attempts") or [] for c in a]
    out += [f"draft rejected {a}" for a in dict.fromkeys(attempts)]
    out += [f"not sure: {r}" for r in s.get("not_sure_reasons") or []]
    return out


def table(scored: list[dict], key: str) -> list[str]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for s in scored:
        if s.get(key):
            groups[s[key]].append(s)
    lines = [f"| {key} | Cases | Behaviour right | All checks passed | Rate | Median s | p95 s |", "|---|---|---|---|---|---|---|"]
    rows = list(groups.items())
    if key == "category":
        rows.append(("**total**", scored))
    for name, group in rows:
        seconds = [s["seconds"] for s in group]
        passed = sum(s["passed"] for s in group)
        lines.append(f"| {name} | {len(group)} | {sum(bool(s['behaviour_ok']) for s in group)} | {passed} | "
                     f"{100 * passed / len(group):.0f} % | {median(seconds):.1f} | {p95(seconds):.1f} |")
    return lines


def report(cases: list[dict], scored: list[dict], records: dict) -> str:
    by_id = {c["id"]: c for c in cases}
    lines = ["## Per category", "", *table(scored, "category"), "", "## Per expected behaviour", "",
             *table(scored, "expected_behaviour"), "", "## Per language", "", *table(scored, "language"), "",
             "## Dialect cases per region", "", *table(scored, "region"), ""]
    confusion = Counter((s["expected_behaviour"], s["behaviour"]) for s in scored if not s["behaviour_ok"])
    lines += ["## Wrong behaviour (expected → got)", ""]
    lines += [f"- {e} → {g}: {n}" for (e, g), n in confusion.most_common()]
    checks = Counter()
    for r in records.values():
        for attempt in answer_of(r).get("failed_attempts") or []:
            checks.update(c["id"] for c in attempt)
    lines += ["", "## Rejected drafts (failed_attempts) by check", ""]
    lines += [f"- {check}: {n}" for check, n in checks.most_common()] or ["- none"]
    lines += ["", timing_report(scored), "", "## Failed cases", ""]
    for s in scored:
        if s["passed"]:
            continue
        case = by_id[s["id"]]
        text = (s.get("text") or "(no answer)").replace("\n", " ")
        history = " (follow-up)" if case.get("history") else ""
        lines += [f"### {s['id']} · {case['category']} · {case['language']}{history}",
                  f"- Input: „{case['input'].replace(chr(10), ' ')}“",
                  f"- Expected: `{case['expected_behaviour']}`, {case['expected_result']}",
                  f"- Got: `{s['behaviour']}` (route {s.get('route')}): {text[:400]}",
                  f"- Why: {'; '.join(reasons(s, records.get(s['id'])))[:600]}", ""]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--cases", type=Path, default=CASES_FILE)
    parser.add_argument("--category")
    parser.add_argument("--ids", help="comma-separated case ids")
    parser.add_argument("--out", type=Path, help="write per-case results and records as JSON")
    parser.add_argument("--rescore", type=Path, help="re-score the records of an earlier --out file, no model calls")
    parser.add_argument("--markdown", type=Path, help="write the report here instead of stdout")
    args = parser.parse_args()

    cases = [{**c, "set": "synthetic"} for c in json.loads(args.cases.read_text(encoding="utf-8"))["cases"]]
    if args.category:
        cases = [c for c in cases if c["category"] == args.category]
    if args.ids:
        cases = [c for c in cases if c["id"] in args.ids.split(",")]

    if args.rescore:
        stored = json.loads(args.rescore.read_text(encoding="utf-8"))
        records = stored["records"]
        old = {s["id"]: s for s in stored["cases"]}
        cases = [c for c in cases if c["id"] in old]
        scored = []
        for case in cases:
            s = score(case, plain_spaces(records.get(case["id"])))
            s.update(seconds=old[case["id"]]["seconds"], timings=old[case["id"]].get("timings") or [])
            scored.append(s)
    else:
        from src.answer import respond_for_eval

        def get(case: dict) -> dict | None:
            history = _history(case)
            return respond_for_eval(case["input"], case.get("language"), *([history] if history else []))

        scored = run(cases, lambda case: plain_spaces(get(case)), log=lambda line: print(line, flush=True))
        records = run.records  # type: ignore[attr-defined]

    for case, s in zip(cases, scored):
        record = records.get(case["id"])
        s.update(category=case["category"], language=case["language"], region=case.get("region"))
        s["no_calculation"] = bool(case.get("expected_amounts") and s["behaviour"] == "answer"
                                   and not (record or {}).get("calculator_output"))
        s["passed"] = s["passed"] and not s["no_calculation"]

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps({"cases": scored, "records": records}, ensure_ascii=False, indent=1, default=str),
                            encoding="utf-8")
    text = report(cases, scored, records)
    if args.markdown:
        args.markdown.write_text(text + "\n", encoding="utf-8")
    else:
        print("\n" + text)
    print(f"passed {sum(s['passed'] for s in scored)}/{len(scored)}")


if __name__ == "__main__":
    main()
