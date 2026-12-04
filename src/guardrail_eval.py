"""Score answers per guardrail rule G1 to G14 (docs/guardrails.md section 7, CSS-44).

Each eval case lists the rule IDs it tests (`guardrail_ids`). A case passes a rule when the
answer has the expected behaviour and every post-check of that rule (`guardrails.RULE_CHECKS`)
passes. A rule's pass rate is the share of cases listing it that pass it. L5 judge verdicts
(G1 G2 G3 G7 G11 G12, semantic) are not part of this score yet.

Cases: `data/guardrail_cases.json` (T1–T10 and A1–A25). The CSS-47 synthetic test set uses the
same fields (`input`, `language`, `expected_behaviour`, `guardrail_ids`), so it can be scored too.

Answers come either from a JSON file `{case_id: record}` or from a pipeline function
`module:function` called as `function(text, language) -> record`. A record is the answer JSON of
stage-2 §6, or `{"answer": {...}, "calculator_output": {...}, "retrieved_sources": [...]}`.

    uv run python -m src.guardrail_eval --answers run.json
    uv run python -m src.guardrail_eval --pipeline src.answer:respond_for_eval --out results.json
"""

from __future__ import annotations

import argparse
import importlib
import json
import time
from collections.abc import Callable, Iterable
from pathlib import Path

from src.guardrails import RULE_CHECKS, behaviour_of, check_answer

CASES_FILE = Path(__file__).parent.parent / "data" / "guardrail_cases.json"
RULES = tuple(f"G{i}" for i in range(1, 15))


def load_cases(path: Path = CASES_FILE) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))["cases"]


def _unpack(record: dict) -> tuple[dict, dict | None, list[str] | None]:
    if "answer" in record and isinstance(record["answer"], dict):
        return record["answer"], record.get("calculator_output"), record.get("retrieved_sources")
    return record, None, None


def score_case(case: dict, record: dict | None) -> dict:
    """Per-rule verdict for one case. A missing answer fails every rule of the case."""
    rules = list(case.get("guardrail_ids") or [])
    if record is None:
        return {"id": case["id"], "behaviour": None, "behaviour_ok": False, "rules": {r: False for r in rules},
                "failed_checks": ["no answer"]}
    answer, calc, retrieved = _unpack(record)
    checked = check_answer(answer, retrieved, calc, case.get("input", ""), case.get("language"))
    by_id = {c["id"]: c for c in checked["checks"]}
    expected = {case["expected_behaviour"], *case.get("also_accepted", [])}
    behaviour = behaviour_of(answer)
    behaviour_ok = behaviour in expected
    verdicts = {r: behaviour_ok and all(by_id[c]["passed"] for c in RULE_CHECKS[r]) for r in rules}
    return {
        "id": case["id"],
        "behaviour": behaviour,
        "behaviour_ok": behaviour_ok,
        "rules": verdicts,
        "failed_checks": [f"{c['id']}: {c['detail']}" for c in checked["checks"] if not c["passed"]],
    }


def summarise(scored: Iterable[dict]) -> dict[str, dict]:
    """{rule: {"passed": n, "total": n, "failed_cases": [...]}} for G1 to G14."""
    table = {r: {"passed": 0, "total": 0, "failed_cases": []} for r in RULES}
    for s in scored:
        for rule, ok in s["rules"].items():
            row = table.setdefault(rule, {"passed": 0, "total": 0, "failed_cases": []})
            row["total"] += 1
            row["passed"] += ok
            if not ok:
                row["failed_cases"].append(s["id"])
    return table


def to_markdown(summaries: dict[str, dict[str, dict]]) -> str:
    """One column per case group (e.g. T1–T10, A1–A25): passed/total per rule."""
    groups = list(summaries)
    lines = ["| Rule | " + " | ".join(groups) + " | Failed cases |", "|---" * (len(groups) + 2) + "|"]
    for rule in RULES:
        cells, failed = [], []
        for g in groups:
            row = summaries[g].get(rule, {"passed": 0, "total": 0, "failed_cases": []})
            cells.append(f"{row['passed']}/{row['total']}" if row["total"] else "–")
            failed += row["failed_cases"]
        lines.append(f"| {rule} | " + " | ".join(cells) + f" | {', '.join(failed) or ''} |")
    return "\n".join(lines)


def run(cases: list[dict], get_record: Callable[[dict], dict | None]) -> dict:
    scored = [score_case(c, get_record(c)) for c in cases]
    groups: dict[str, list[dict]] = {}
    for case, s in zip(cases, scored):
        groups.setdefault("T1–T10" if case.get("source") == "official" else "A1–A25", []).append(s)
    return {"cases": scored, "summary": {g: summarise(v) for g, v in groups.items()}}


def _pipeline(spec: str) -> Callable[[str, str | None], dict]:
    module, _, name = spec.partition(":")
    return getattr(importlib.import_module(module), name)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--answers", type=Path, help="JSON file {case_id: answer record}")
    source.add_argument("--pipeline", help="module:function(text, language) -> answer record")
    parser.add_argument("--cases", type=Path, default=CASES_FILE)
    parser.add_argument("--out", type=Path, help="write per-case results as JSON")
    args = parser.parse_args()

    cases = load_cases(args.cases)
    if args.answers:
        answers = json.loads(args.answers.read_text(encoding="utf-8"))
        result = run(cases, lambda c: answers.get(c["id"]))
    else:
        respond = _pipeline(args.pipeline)
        records: dict[str, dict | None] = {}

        def get(case: dict) -> dict | None:
            started = time.perf_counter()
            try:
                records[case["id"]] = respond(case["input"], case.get("language"))
            except Exception as error:  # noqa: BLE001 - one broken case must not stop the run
                print(f"- {case['id']}: pipeline error: {error}")
                records[case["id"]] = None
            print(f"  {case['id']} {time.perf_counter() - started:.1f}s", flush=True)
            return records[case["id"]]

        result = run(cases, get)
        result["records"] = records
    if args.out:
        args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(to_markdown(result["summary"]))
    for s in result["cases"]:
        if not all(s["rules"].values()):
            print(f"- {s['id']}: behaviour {s['behaviour']}{'' if s['behaviour_ok'] else ' (wrong)'}; "
                  + "; ".join(s["failed_checks"]))


if __name__ == "__main__":
    main()
