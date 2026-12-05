"""CSS-60: why does a case need a second 70B draft? Prints the failed checks of every draft.

A second draft is invisible in the answer when it passes (only `failed_attempts` of a fallback is
kept), so this runs the case in process and records every check_answer() call of the output check.

    uv run --group search python scripts/first_draft_checks.py T2            # needs .env (gateway)
    uv run --group search python scripts/first_draft_checks.py T2 T9 --runs 3 --text

Per case and run: one line per draft with the failed check IDs and their details; with --text the
draft's answer text too (the cases are the public test cases, no caller data). Nothing is stored.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import guardrails  # noqa: E402


def load_case(case_id: str) -> dict:
    data = json.loads((ROOT / "data" / "guardrail_cases.json").read_text(encoding="utf-8"))
    for case in data["cases"] if isinstance(data, dict) else data:
        if case["id"] == case_id:
            return {"text": case["input"], "lang": case.get("language")}
    from src.testset import load_cases

    for case in load_cases():
        if case["id"] == case_id:
            return {"text": case["input"], "lang": case.get("language")}
    raise SystemExit(f"unknown case {case_id}")


def drafts_of(case: dict) -> tuple[list[dict], dict]:
    """Run one turn; return every checked draft (in order) and the final answer."""
    from src.answer import respond

    seen: list[dict] = []
    original = guardrails.check_answer

    def recording(answer_json, *args, **kwargs):
        checked = original(answer_json, *args, **kwargs)
        seen.append(checked)
        return checked

    guardrails.check_answer = recording
    try:
        record = respond(case["text"], case["lang"])
    finally:
        guardrails.check_answer = original
    return seen, record["answer"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("cases", nargs="+", help="case ids, e.g. T2 or t015")
    parser.add_argument("--runs", type=int, default=2)
    parser.add_argument("--text", action="store_true", help="also print each draft's answer text")
    args = parser.parse_args(argv)
    for case_id in args.cases:
        case = load_case(case_id)
        tally: Counter[str] = Counter()
        for n in range(1, args.runs + 1):
            drafts, final = drafts_of(case)
            print(f"\n## {case_id} run {n}: {len(drafts)} check pass(es), final route {final.get('route')}")
            for i, draft in enumerate(drafts, 1):
                bad = guardrails.failed(draft)
                tally.update(c["id"] for c in bad)
                print(f"  draft {i}: " + ("all checks pass" if not bad else ", ".join(c["id"] for c in bad)))
                for c in bad:
                    print(f"    - {c['id']} ({c['rule']}): {c['detail']}")
                if args.text:
                    print("    text: " + (draft.get("answer_text") or "").replace("\n", " / "))
                    if draft.get("calculation"):
                        print(f"    calculation: {draft['calculation']}")
        print(f"\n{case_id}: failed checks over {args.runs} run(s): {dict(tally) or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
