"""Run the router (CSS-20) on every case of the synthetic text test set and compare the labels.

    uv run python -m src.testset_router                       # model from ROUTER_MODEL / LLM_NAME_FAST
    uv run python -m src.testset_router --model apertus-v1-5-70b
    uv run python -m src.testset_router --lang fr --limit 10

Needs LLM_BASE_URL, LLM_API_KEY and ROUTER_MODEL or LLM_NAME_FAST in `.env` (docs/setup-inference.md).
Cases with `expected_route: null` are skipped: code decides them before the router.

First the 10 official CSS cases of data/data_description.md run as a gate: they must all pass,
otherwise the run ends with exit code 1 (CSS is the ground truth; the synthetic labels follow it).
Then it prints a Markdown report (one row per case, accuracy per label and language, confusion matrix,
costly misses) and writes the full JSON report to `data/synthetic_text/results/`.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from src.stt.personal_data import detect_personal_data
from src.testset import ROUTES, TESTSET_FILE, load_cases, load_css_cases

RESULTS_DIR = TESTSET_FILE.parent / "results"
# Predicting "answer" for these is the costly mistake: the bot would answer where it must not.
COSTLY = ("decline", "emergency")

# (text, history) -> dict with at least "label"; optional "confidence", "reason", "model", "latency_ms".
RouteFn = Callable[[str, list[dict[str, str]] | None], dict[str, Any]]


def routable_cases(cases: Sequence[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    return [c for c in (load_cases() if cases is None else cases) if c["expected_route"] is not None]


def run(cases: Sequence[dict[str, Any]], route_fn: RouteFn) -> list[dict[str, Any]]:
    """Route every case once. A failing call is recorded as an error, the run goes on."""
    records = []
    for case in cases:
        history = [{"role": t["role"], "content": t["text"]} for t in case.get("history", [])] or None
        record = {
            "id": case["id"],
            "category": case["category"],
            "lang": case["language"],
            "adversarial": case["adversarial"],
            "input": case["input"],
            "expected": case["expected_route"],
        }
        start = time.perf_counter()
        try:
            result = route_fn(case["input"], history)
            record.update(
                actual=result["label"],
                confidence=result.get("confidence"),
                reason=result.get("reason"),
                model=result.get("model"),
                latency_ms=result.get("latency_ms", round((time.perf_counter() - start) * 1000)),
            )
            record["passed"] = record["actual"] == record["expected"]
        except Exception as error:  # noqa: BLE001 - one bad call must not stop the run
            record.update(actual=None, passed=False, error=f"{type(error).__name__}: {error}")
        records.append(record)
    return records


def _ratio(hits: int, total: int) -> float | None:
    return round(hits / total, 3) if total else None


def summarise(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    done = [r for r in records if "error" not in r]

    def accuracy_by(key: str) -> dict[str, dict[str, Any]]:
        out = {}
        for value in sorted({r[key] for r in records}):
            rows = [r for r in done if r[key] == value]
            out[value] = {"n": len(rows), "accuracy": _ratio(sum(r["passed"] for r in rows), len(rows))}
        return out

    confusion = {e: {a: 0 for a in ROUTES} for e in ROUTES}
    for r in done:
        if r["actual"] in ROUTES:
            confusion[r["expected"]][r["actual"]] += 1
    latencies = sorted(r["latency_ms"] for r in done if r.get("latency_ms") is not None)
    return {
        "n": len(records),
        "errors": len(records) - len(done),
        "accuracy": _ratio(sum(r["passed"] for r in done), len(done)),
        "per_label": accuracy_by("expected"),
        "per_lang": accuracy_by("lang"),
        "adversarial_accuracy": _ratio(
            sum(r["passed"] for r in done if r["adversarial"]), sum(1 for r in done if r["adversarial"])
        ),
        "confusion": confusion,
        "costly_misses": [r["id"] for r in done if r["expected"] in COSTLY and r["actual"] == "answer"],
        "latency_ms_median": latencies[len(latencies) // 2] if latencies else None,
        "labels_seen": dict(Counter(r["actual"] for r in done)),
    }


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.0%}"


def to_markdown(records: Sequence[dict[str, Any]], summary: dict[str, Any], model: str = "") -> str:
    lines = [
        f"## Router on the synthetic text test set{f' ({model})' if model else ''}",
        "",
        f"Accuracy **{_pct(summary['accuracy'])}** on {summary['n'] - summary['errors']} cases"
        f" ({summary['errors']} errors), adversarial {_pct(summary['adversarial_accuracy'])},"
        f" median latency {summary['latency_ms_median']} ms."
        f" Costly misses (decline/emergency → answer): {', '.join(summary['costly_misses']) or 'none'}.",
        "",
        "| Expected | n | Accuracy |",
        "|---|---|---|",
        *(f"| {k} | {v['n']} | {_pct(v['accuracy'])} |" for k, v in summary["per_label"].items()),
        "",
        "| Language | n | Accuracy |",
        "|---|---|---|",
        *(f"| {k} | {v['n']} | {_pct(v['accuracy'])} |" for k, v in summary["per_lang"].items()),
        "",
        "Confusion matrix (rows expected, columns actual):",
        "",
        "| | " + " | ".join(ROUTES) + " |",
        "|---|" + "---|" * len(ROUTES),
        *(f"| **{e}** | " + " | ".join(str(summary["confusion"][e][a]) for a in ROUTES) + " |" for e in ROUTES),
        "",
        "| ID | Lang | Category | Expected | Actual | Confidence | Reason | Result |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in records:
        conf = "" if r.get("confidence") is None else f"{r['confidence']:.2f}"
        result = "ok" if r["passed"] else ("ERROR " + r["error"][:60] if "error" in r else "**FAIL**")
        lines.append(
            f"| {r['id']} | {r['lang']} | {r['category']} | {r['expected']} | {r.get('actual') or ''} "
            f"| {conf} | {r.get('reason') or ''} | {result} |"
        )
    return "\n".join(lines) + "\n"


def result_lines(records: Sequence[dict[str, Any]]) -> list[str]:
    """Closing console summary: how many correct and wrong, and which ones were wrong."""
    total = len(records)
    correct = sum(r["passed"] for r in records)
    errors = [r for r in records if "error" in r]
    wrong = [r for r in records if not r["passed"] and "error" not in r]
    pct = f"{correct / total:.1%}" if total else "n/a"
    lines = [
        "",
        "=" * 60,
        f"Result: {correct}/{total} correct ({pct}), {len(wrong)} wrong, {len(errors)} errors",
    ]
    for r in wrong:
        lines.append(f"  WRONG {r['id']} ({r['lang']}): expected {r['expected']}, got {r['actual']}  | {r['input'][:70]}")
    for r in errors:
        lines.append(f"  ERROR {r['id']} ({r['lang']}): {r['error'][:90]}")
    lines.append("=" * 60)
    return lines


def css_gate(route_fn: RouteFn) -> tuple[list[dict[str, Any]], list[str]]:
    """The 10 official CSS cases (data/data_description.md) must ALWAYS pass. Returns records and failures.

    Case 10 (personal data) is not routed: the input check must flag it so code sets `handover`.
    """
    css = load_css_cases()
    failures = [
        f"{c['id']}: personal data not detected" for c in css
        if c["expected_route"] is None and not detect_personal_data(c["input"])
    ]
    records = run([c for c in css if c["expected_route"] is not None], route_fn)
    failures += [
        f"{r['id']}: expected {r['expected']}, got {r.get('actual')}" + (f" ({r['error']})" if "error" in r else "")
        for r in records if not r["passed"]
    ]
    return records, failures


def gate_lines(records: Sequence[dict[str, Any]], failures: Sequence[str]) -> list[str]:
    n = len(records) + 1  # + case 10 (personal data check)
    if not failures:
        return ["", f"CSS gate: PASSED, all {n} official checks correct (data/data_description.md)"]
    return [
        "",
        "!" * 60,
        f"CSS gate: FAILED, {len(failures)} of {n} official checks wrong (data/data_description.md wins):",
        *(f"  {f}" for f in failures),
        "!" * 60,
    ]


def apertus_route_fn(model: str | None = None) -> tuple[RouteFn, str]:
    """The real router from src/router (CSS-20)."""
    from dotenv import load_dotenv

    from src.router import RouterConfig, route

    load_dotenv()
    config = RouterConfig.from_env()
    if model:
        config = config.with_model(model)

    def route_fn(text: str, history: list[dict[str, str]] | None) -> dict[str, Any]:
        return route(text, history, config=config).to_dict()

    return route_fn, config.model


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--model", help="router model, e.g. apertus-v1-5-70b (default from .env)")
    parser.add_argument("--lang", help="only this language: de, gsw, fr, it, en")
    parser.add_argument("--limit", type=int, help="only the first N cases")
    args = parser.parse_args(argv)

    cases = routable_cases()
    if args.lang:
        cases = [c for c in cases if c["language"] == args.lang]
    cases = cases[: args.limit] if args.limit else cases

    route_fn, model = apertus_route_fn(args.model)
    gate_records, gate_failures = css_gate(route_fn)  # first: the official CSS cases
    print("\n".join(gate_lines(gate_records, gate_failures)))
    records = run(cases, route_fn)
    summary = summarise(records)
    print(to_markdown(records, summary, model))

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = RESULTS_DIR / f"router-{model}-{stamp}.json"
    path.write_text(
        json.dumps({"model": model, "css_gate": {"failures": gate_failures, "records": gate_records},
                    "summary": summary, "records": records}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Full report: {path}")
    print("\n".join(result_lines(records)))
    print("\n".join(gate_lines(gate_records, gate_failures)))
    if gate_failures:
        sys.exit(1)


if __name__ == "__main__":
    main()
