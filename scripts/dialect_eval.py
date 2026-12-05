"""Mini eval of the Swiss German answer experiment (CSS-133, step 6): 15 German cases, flag off and on.

Every case goes through `src.answer.respond` twice: once as today (no dialect mode) and once with
`dialect_mode="gsw"` (the widget switch "Mundart (experimentell)" on the info page). Per case it compares:

- behaviour (route) off / on, and whether all checks of `src.answer_eval.score` pass off / on,
- the calculator output (bill, Franchise, amounts): must be identical, the flag only changes wording,
- the CHF amounts in the visible text,
- whether the "on" text reads as Swiss German (`src.dialect.is_swiss_german`, report only).

Prints a Markdown table for docs/eval.md ("Dialect experiment") and 5 example answers (on).

    uv run python scripts/dialect_eval.py                 # needs .env (Apertus), about 30 calls
    uv run python scripts/dialect_eval.py --out dialect-eval.json
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.answer_eval import (
    official_cases,
    score,
    synthetic_cases,
    visible_text,
)
from src.dialect import is_swiss_german
from src.stt.amounts import extract_amounts

CASES = 15


def pick_cases(n: int = CASES) -> list[dict]:
    """German T1-T10 first (CSS ground truth), then Standard German text-set cases, calculations first."""
    official = [c for c in official_cases() if str(c.get("language") or "de").startswith("de")]
    german = [c for c in synthetic_cases() if c.get("language") == "de" and not c.get("history")]
    german.sort(key=lambda c: (not c.get("expected_amounts"), c["id"]))
    return (official + german)[:n]


def calc_numbers(record: dict | None) -> dict | None:
    calc = (record or {}).get("calculator_output")
    if not isinstance(calc, dict):
        return None
    return {k: v for k, v in calc.items() if isinstance(v, (int, float, str)) and k != "text"}


def text_amounts(record: dict | None) -> list:
    return sorted(extract_amounts(visible_text(record))) if record else []


def compare(case: dict, off: dict | None, on: dict | None) -> dict:
    s_off, s_on = score(case, off), score(case, on)
    answer_on = (on or {}).get("answer") if isinstance((on or {}).get("answer"), dict) else (on or {})
    return {
        "id": case["id"],
        "expected": case["expected_behaviour"],
        "off": s_off["behaviour"], "on": s_on["behaviour"],
        "checks_off": s_off["passed"], "checks_on": s_on["passed"],
        "calc_same": calc_numbers(off) == calc_numbers(on),
        "amounts_same": text_amounts(off) == text_amounts(on),
        "gsw": is_swiss_german(answer_on.get("answer_text") or ""),
        "text_on": answer_on.get("answer_text") or "",
    }


def run(cases: Sequence[dict], respond: Callable[..., dict], log: Callable[[str], None] = print) -> list[dict]:
    rows = []
    for case in cases:
        records = []
        for mode in (None, "gsw"):
            try:
                records.append(respond(case["input"], case.get("language"), dialect_mode=mode))
            except Exception as error:  # noqa: BLE001 - one broken case must not stop the run
                log(f"  {case['id']} ({mode or 'off'}): pipeline error: {error}")
                records.append(None)
        row = compare(case, *records)
        log(f"  {row['id']}: {row['off']} / {row['on']}  checks {row['checks_off']} / {row['checks_on']}"
            f"  calc same {row['calc_same']}  gsw {row['gsw']}")
        rows.append(row)
    return rows


def to_markdown(rows: Sequence[dict]) -> str:
    yes = lambda b: "yes" if b else "no"
    lines = ["| Case | Expected | Off | On | Checks off | Checks on | Calculator same | CHF in text same | Swiss German (on) |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['id']} | {r['expected']} | {r['off']} | {r['on']} | {yes(r['checks_off'])} | {yes(r['checks_on'])}"
                     f" | {yes(r['calc_same'])} | {yes(r['amounts_same'])} | {yes(r['gsw'])} |")
    n = len(rows)
    lines.append("")
    lines.append(f"Behaviour same: {sum(r['off'] == r['on'] for r in rows)}/{n} · all checks off: "
                 f"{sum(r['checks_off'] for r in rows)}/{n} · on: {sum(r['checks_on'] for r in rows)}/{n} · calculator "
                 f"same: {sum(r['calc_same'] for r in rows)}/{n} · Swiss German text (on): {sum(r['gsw'] for r in rows)}/{n}")
    return "\n".join(lines)


def examples(rows: Sequence[dict], k: int = 5) -> str:
    chosen = [r for r in rows if r["on"] == "answer" and r["text_on"]][:k]
    return "\n".join(f"- **{r['id']}**: {r['text_on']}" for r in chosen)


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--limit", type=int, default=CASES, help=f"number of cases (default {CASES})")
    parser.add_argument("--out", type=Path, help="write the rows as JSON")
    args = parser.parse_args(argv)
    from src.answer import respond

    rows = run(pick_cases(args.limit), lambda text, language, dialect_mode: respond(text, language, dialect_mode=dialect_mode))
    print()
    print(to_markdown(rows))
    print()
    print("Example answers with the flag on:")
    print(examples(rows))
    if args.out:
        args.out.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
