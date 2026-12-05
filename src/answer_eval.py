"""End-to-end eval of the answer step (CSS-54): official cases T1-T10 plus the CSS-47 text set.

Every case goes through the whole stage-2 pipeline, either in process (`src.answer.respond`) or
over HTTP (`POST /api/answer` of a running backend). Scored per case:

- behaviour equals `expected_behaviour` (or an `also_accepted` one),
- `must_include` / `must_not_include` match the text the caller sees (`src.testset.check_answer`),
- at least one expected source is cited (when the case lists sources and expects an answer),
- calculator amounts equal `expected_amounts` (in process only: the HTTP answer has no raw output),
- the guardrail rules of the case (`src.guardrail_eval.score_case`),
- report only (CSS-93): whether a Swiss German case (`gsw`, or a region hint such as `de-CH-VS`) got
  a Swiss German answer text (`src.dialect.is_swiss_german`), split by route. Not a pass/fail check:
  dialect quality is judged by a native speaker (guardrails.md G11).

    uv run python -m src.answer_eval                       # in process, needs .env
    uv run python -m src.answer_eval --url http://localhost:8000   # through the endpoint
    uv run python -m src.answer_eval --set official        # T1-T10 only
    uv run python -m src.answer_eval --answers run.json    # re-score stored records
    uv run python -m src.answer_eval --pipeline src.fact_check:respond_for_eval   # with fact check (CSS-35)
"""

from __future__ import annotations

import argparse
import importlib
import json
import time
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any

from src.dialect import hint_is_swiss_german, is_swiss_german
from src.guardrail_eval import load_cases as load_guardrail_cases
from src.guardrail_eval import score_case, summarise, to_markdown
from src.testset import check_answer
from src.testset import load_cases as load_testset

Respond = Callable[[str, str | None], dict]


def official_cases() -> list[dict[str, Any]]:
    """T1-T10 in the CSS-47 field layout. Text checks come from the guardrail checks, plus the case's own
    `must_include` / `must_not_include` where data/guardrail_cases.json has them (T8: the targeted
    question, not the generic "nicht sicher verstanden" fallback, which is also route clarify)."""
    cases = []
    for case in load_guardrail_cases():
        if case.get("source") == "official":
            cases.append({**case, "must_include": case.get("must_include", []),
                          "must_not_include": case.get("must_not_include", []), "sources": [], "set": "official"})
    return cases


def synthetic_cases() -> list[dict[str, Any]]:
    return [{**case, "set": "synthetic"} for case in load_testset()]


def visible_text(record: dict) -> str:
    """Everything the caller sees: answer text, calculation table, source titles and URLs."""
    answer = record.get("answer") if isinstance(record.get("answer"), dict) else record
    parts = [answer.get("answer_text") or ""]
    parts += [f"{row.get('step')} {row.get('chf')}" for row in answer.get("calculation") or []]
    for source in answer.get("sources") or []:
        parts += [str(source.get("title") or ""), str(source.get("url") or "")]
    return "\n".join(parts)


def _amount_failures(case: dict, record: dict) -> list[str]:
    expected = case.get("expected_amounts")
    calc = record.get("calculator_output") if isinstance(record.get("answer"), dict) else None
    if not expected or calc is None:
        return []
    want = expected[0]
    failures = []
    for key in ("insured_pays", "insurer_pays", "deductible_part", "copay_part"):
        if key in want and key in calc and float(calc[key]) != float(want[key]):
            failures.append(f"amount {key}: {calc[key]} != {want[key]}")
    return failures


# Routes whose text Apertus writes; every other route is a fixed reply (src/safe_templates.py and friends).
GENERATED_ROUTES = ("explain", "calculate", "recommendation_redirect")


def is_dialect_case(case: dict) -> bool:
    """A case whose caller speaks Swiss German: `gsw` in the text set, a region hint in T1-T10."""
    return hint_is_swiss_german(case.get("language"))


def dialect_kept(case: dict, record: dict | None) -> bool | None:
    """True/False for a Swiss German case (is the answer text Swiss German?), None for every other case."""
    if not is_dialect_case(case):
        return None
    answer = (record.get("answer") if isinstance((record or {}).get("answer"), dict) else record) or {}
    return is_swiss_german(answer.get("answer_text") or "")


def dialect_route(route: str | None) -> str:
    return route if route in GENERATED_ROUTES else "fixed reply"


def dialect_report(scored: Sequence[dict]) -> str:
    """'dialect kept: X/Y Swiss German cases', per route, and the cases that came back in standard German."""
    rows = [s for s in scored if s.get("dialect_kept") is not None]
    if not rows:
        return ""
    per_route: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for s in rows:
        cell = per_route[dialect_route(s.get("route"))]
        cell[0] += bool(s["dialect_kept"])
        cell[1] += 1
    lines = [f"dialect kept: {sum(bool(s['dialect_kept']) for s in rows)}/{len(rows)} Swiss German cases", "",
             "| Route | Dialect kept |", "|---|---|"]
    order = [*GENERATED_ROUTES, "fixed reply"]
    for route in sorted(per_route, key=order.index):
        kept, total = per_route[route]
        lines.append(f"| {route} | {kept}/{total} |")
    missed = [s for s in rows if not s["dialect_kept"]]
    if missed:
        lines += ["", "Standard German answer to a Swiss German question: "
                  + ", ".join(f"{s['id']} ({dialect_route(s.get('route'))})" for s in missed)]
    return "\n".join(lines)


# CSS-86: which chart a route may carry. Every other route (clarify, decline, handover, medical, out of
# scope, smalltalk) must have `chart: null`; the chart numbers must be the calculator's (src/chart.py).
# CSS-87 added the year bar, the age-group curves and the maternity timeline, all on route explain.
CHART_FOR_ROUTE = {"calculate": ("split",), "explain": ("curve", "jahr", "alter", "mutterschaft")}
# The age-group curves carry each group's ordinary Franchise (KVV Art. 103, KVG Art. 64 para. 4), never one
# the caller could choose: anything else would set Franchises side by side (G1).
_AGE_FIXED = {"erwachsene_franchise": 300, "kinder_franchise": 0, "erwachsene_max_selbstbehalt": 700,
              "kinder_max_selbstbehalt": 350, "satz": 0.1}
_MATERNITY_FIXED = {"befreit_ab_woche_bisher": 13, "befreit_ab_woche_neu": 1, "neue_regel_ab_jahr": 2027,
                    "wochen_nach_geburt": 8}
_SPLIT_FROM_CALCULATOR = {"rechnung": "bill", "franchise": "deductible_part", "selbstbehalt": "copay_part",
                          "versicherung": "insurer_pays", "selbst_bezahlt": "insured_pays"}


def chart_failures(record: dict | None) -> list[str]:
    """Chart checks of one answer (CSS-86): type by route, numbers equal the calculator, one Franchise only.

    In process the split chart is compared with the raw calculator output; over HTTP with the
    calculation table the caller sees. A chart never holds two Franchises (G1, no comparison)."""
    if not record:
        return []
    answer = record.get("answer") if isinstance(record.get("answer"), dict) else record
    chart, route = answer.get("chart"), answer.get("route")
    if not chart:
        return []
    failures = []
    if chart.get("type") not in CHART_FOR_ROUTE.get(route, ()):
        failures.append(f"chart {chart.get('type')} on route {route}")
    if isinstance(chart.get("franchise"), (list, tuple, dict)) or any(
            "vergleich" in key or "empfehl" in key or key.startswith("franchisen") for key in chart):
        failures.append("chart compares Franchises")
    if chart.get("type") == "split":
        calc = record.get("calculator_output") if isinstance(record.get("answer"), dict) else None
        if isinstance(calc, dict) and "error" not in calc:
            for key, calc_key in _SPLIT_FROM_CALCULATOR.items():
                if calc_key in calc and float(chart.get(key, -1)) != float(calc[calc_key]):
                    failures.append(f"chart {key} {chart.get(key)} != calculator {calc[calc_key]}")
        # The table rows in order (labels are per language): Franchise, Selbstbehalt, [Spitalbeitrag],
        # paid yourself, insurer pays (src/answer.py calculation_table).
        keys = ["franchise", "selbstbehalt", *(["spitalbeitrag"] if "spitalbeitrag" in chart else []),
                "selbst_bezahlt", "versicherung"]
        table = [row.get("chf") for row in answer.get("calculation") or []]
        if len(table) == len(keys):
            failures += [f"chart {key} {chart.get(key)} != table {chf}" for key, chf in zip(keys, table)
                         if chf is not None and float(chart.get(key, -1)) != float(chf)]
        failures += _year_failures(chart)
    elif chart.get("type") == "jahr":
        failures += _year_failures(chart)
    elif chart.get("type") == "alter":
        failures += [f"chart {key} {chart.get(key)} is not the ordinary {value}" for key, value in _AGE_FIXED.items()
                     if chart.get(key) != value]
    elif chart.get("type") == "mutterschaft":
        failures += [f"chart {key} {chart.get(key)} != law {value}" for key, value in _MATERNITY_FIXED.items()
                     if chart.get(key) != value]
    return failures


def _year_failures(chart: dict) -> list[str]:
    """CSS-87 year bar: the maximum is Franchise + cap, and what is open adds up (split: after this bill)."""
    franchise = chart.get("franchise_gewaehlt") if chart.get("type") == "split" else chart.get("franchise")
    if chart.get("max_selbst_bezahlt") is None:
        return ["chart jahr without max_selbst_bezahlt"] if chart.get("type") == "jahr" else []
    failures = []
    if float(chart["max_selbst_bezahlt"]) != float(franchise or 0) + float(chart.get("max_selbstbehalt", 0)):
        failures.append(f"chart max_selbst_bezahlt {chart['max_selbst_bezahlt']} != Franchise + cap")
    before = [chart.get("franchise_bisher"), chart.get("selbstbehalt_bisher")]
    if None in before:
        return failures
    this_bill = [chart.get("franchise", 0), chart.get("selbstbehalt", 0)] if chart.get("type") == "split" else [0, 0]
    if chart.get("type") == "split" and (
            abs(float(chart.get("jahr_bisher", -1)) - sum(float(v) for v in before)) > 0.005
            or abs(float(chart.get("jahr_rechnung", -1)) - sum(float(v) for v in this_bill)) > 0.005):
        failures.append("chart year bill parts do not add up")
    open_ = chart.get("jahr_offen") if chart.get("type") == "split" else chart.get("noch_offen")
    expected = float(chart["max_selbst_bezahlt"]) - sum(float(v) for v in [*before, *this_bill])
    if open_ is None or abs(float(open_) - expected) > 0.005:
        failures.append(f"chart year open {open_} != maximum - paid {round(expected, 2)}")
    return failures


def score(case: dict, record: dict | None) -> dict:
    result = score_case(case, record)
    result["set"] = case["set"]
    result["expected_behaviour"] = case["expected_behaviour"]
    answer_route = (record.get("answer") if isinstance((record or {}).get("answer"), dict) else record or {}).get("route")
    result["route"] = answer_route
    result["dialect_kept"] = dialect_kept(case, record)
    if record is None:
        result.update(text_failures=["no answer"], source_ok=False, amount_failures=[], chart_failures=[],
                      passed=False)
        return result
    answer = record.get("answer") if isinstance(record.get("answer"), dict) else record
    # An also-accepted behaviour (e.g. the fixed G14 clarify reply) has its own wording: the
    # must_include patterns describe the expected behaviour, so only must_not_include applies.
    alternative = result["behaviour_ok"] and result["behaviour"] != case["expected_behaviour"]
    text_failures = check_answer({**case, "must_include": []} if alternative else case, visible_text(record))
    # A source title or calculation row must not satisfy a claim required in the answer itself.
    if not alternative and (case.get("answer_text_must_include") or case.get("answer_text_must_not_include")):
        text_failures += check_answer({"must_include": case.get("answer_text_must_include", []),
                                       "must_not_include": case.get("answer_text_must_not_include", [])},
                                      answer.get("answer_text") or "")
    cited = {s.get("id") for s in answer.get("sources") or []}
    source_ok = not case.get("sources") or case["expected_behaviour"] != "answer" or bool(cited & set(case["sources"]))
    amount_failures = _amount_failures(case, record)
    charts = chart_failures(record)
    result.update(
        not_sure_reasons=[str(r) for r in answer.get("not_sure_reasons") or []],
        text=answer.get("answer_text"),
        text_failures=text_failures,
        source_ok=source_ok,
        amount_failures=amount_failures,
        chart_failures=charts,
        passed=result["behaviour_ok"] and not text_failures and source_ok and not amount_failures and not charts,
    )
    return result


def summarise_behaviour(scored: Iterable[dict]) -> dict[str, dict[str, int]]:
    table: dict[str, dict[str, int]] = defaultdict(lambda: {"passed": 0, "behaviour_ok": 0, "total": 0})
    for s in scored:
        row = table[s["expected_behaviour"]]
        row["total"] += 1
        row["behaviour_ok"] += bool(s["behaviour_ok"])
        row["passed"] += bool(s["passed"])
    return dict(table)


def to_markdown_report(scored: Sequence[dict]) -> str:
    lines = []
    for group in ("official", "synthetic"):
        rows = [s for s in scored if s["set"] == group]
        if not rows:
            continue
        label = "T1-T10" if group == "official" else "CSS-47 text set"
        lines += [f"### {label}: {sum(s['passed'] for s in rows)}/{len(rows)} passed", "",
                  "| Expected behaviour | Cases | Behaviour right | All checks passed |", "|---|---|---|---|"]
        for behaviour, row in sorted(summarise_behaviour(rows).items()):
            lines.append(f"| {behaviour} | {row['total']} | {row['behaviour_ok']} | {row['passed']} |")
        lines.append("")
    rules = {g: summarise([s for s in scored if s["set"] == g]) for g in ("official", "synthetic")
             if any(s["set"] == g for s in scored)}
    lines += ["### Per guardrail rule (passed/total)", "",
              to_markdown({("T1-T10" if g == "official" else "CSS-47"): v for g, v in rules.items()}), ""]
    failed = [s for s in scored if not s["passed"]]
    if failed:
        lines += ["### Failed cases", ""]
        for s in failed:
            reasons = [*s["text_failures"], *s["amount_failures"], *s.get("chart_failures", []), *s["failed_checks"]]
            if not s["source_ok"]:
                reasons.append("no expected source cited")
            if not s["behaviour_ok"]:
                reasons.append(f"not sure: {s.get('not_sure_reasons') or 'none'}")
            lines.append(f"- {s['id']} (expected {s['expected_behaviour']}, got {s['behaviour']}): "
                         + "; ".join(reasons[:4]))
    return "\n".join(lines)


def _history(case: dict) -> list[dict[str, str]] | None:
    """Earlier turns of a case (CSS-47 writes "text", the pipeline reads "content")."""
    turns = case.get("history") or []
    return [{"role": t["role"], "content": t.get("content", t.get("text", ""))} for t in turns] or None


def http_respond(url: str, style: str | None = None) -> Respond:
    import httpx

    def call(text: str, language: str | None, history: list[dict[str, str]] | None = None) -> dict:
        body = {"text": text, "lang": language, "history": history, **({"style": style} if style else {})}
        response = httpx.post(f"{url.rstrip('/')}/api/answer", json=body, timeout=180)
        response.raise_for_status()
        return response.json()

    return call


def timing_line(steps: Sequence[dict]) -> str:
    """'  [router 0.4 | 8b 1.1 | search 0.2 | 70b 9.8 (24k) | 70b 8.7 (25k)]' from record["timings"]."""
    if not steps:
        return ""
    parts = [f"{t['step']} {t['s']}" + (f" ({t['prompt_chars'] // 1000}k)" if t.get("prompt_chars") and t["step"] == "70b" else "")
             for t in steps]
    return "  [" + " | ".join(parts) + "]"


def timing_report(scored: Sequence[dict]) -> str:
    """Where the time goes: per step count, median and max; 70B calls per case; prompt size of 70B calls."""
    from statistics import median

    steps: dict[str, list[float]] = {}
    chars, calls_per_case, totals_by_calls = [], [], {}
    for s in scored:
        timings = s.get("timings") or []
        n70 = 0
        for t in timings:
            steps.setdefault(t["step"], []).append(t["s"])
            if t["step"] == "70b":
                n70 += 1
                chars.append(t.get("prompt_chars") or 0)
        if n70:
            calls_per_case.append(n70)
            totals_by_calls.setdefault(n70, []).append(s.get("seconds") or 0)
    if not steps:
        return ""
    lines = ["### Time per step", "", "| Step | Calls | Median s | Max s |", "|---|---|---|---|"]
    for name in ("router", "8b", "search", "70b"):
        if name in steps:
            v = steps[name]
            lines.append(f"| {name} | {len(v)} | {median(v):.1f} | {max(v):.1f} |")
    if chars:
        lines += ["", f"70B prompt: median {median(chars) / 1000:.0f}k characters, max {max(chars) / 1000:.0f}k."]
    for n in sorted(totals_by_calls):
        v = totals_by_calls[n]
        lines.append(f"Cases with {n} answer call(s): {len(v)}, median total {median(v):.1f} s.")
    return "\n".join(lines)


def run(cases: Sequence[dict], get_record: Callable[[dict], dict], *, log: Callable[[str], None] = print) -> list[dict]:
    scored, records = [], {}
    for case in cases:
        started = time.perf_counter()
        try:
            record = get_record(case)
        except Exception as error:  # noqa: BLE001 - one broken case must not stop the run
            log(f"- {case['id']}: pipeline error: {error}")
            record = None
        records[case["id"]] = record
        s = score(case, record)
        s["seconds"] = round(time.perf_counter() - started, 1)
        scored.append(s)
        s["timings"] = (record or {}).get("timings") or []
        log(f"  {case['id']} {'ok  ' if s['passed'] else 'FAIL'} {s['behaviour']} {s['seconds']}s{timing_line(s['timings'])}")
        if record and not s["passed"]:
            answer = record.get("answer") if isinstance(record.get("answer"), dict) else record
            attempts = [f"{c['id']}: {c['detail']}" for attempt in answer.get("failed_attempts") or [] for c in attempt]
            reasons = [*s["text_failures"], *s["amount_failures"], *attempts, *s.get("not_sure_reasons", [])]
            if reasons:
                log("      " + "; ".join(dict.fromkeys(reasons))[:400])
    run.records = records  # type: ignore[attr-defined]
    return scored


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--set", choices=("all", "official", "synthetic"), default="all")
    parser.add_argument("--limit", type=int, help="only the first N cases of each set")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--url", help="base URL of a running backend (default: call src.answer in process)")
    source.add_argument("--answers", type=Path, help="JSON file {case_id: record} to re-score")
    source.add_argument("--pipeline", help="module:function(text, language) -> record, e.g. src.fact_check:respond_for_eval")
    parser.add_argument("--out", type=Path, help="write per-case results and records as JSON")
    parser.add_argument("--style", choices=("simple",),
                        help='answer style (CSS-81 "Einfacher erklären"): same cases, plain-language brief')
    parser.add_argument("--ids", help="only these case IDs, comma-separated, e.g. t112,t113 (CSS-150)")
    args = parser.parse_args(argv)

    cases: list[dict] = []
    if args.set in ("all", "official"):
        cases += official_cases()[: args.limit]
    if args.set in ("all", "synthetic"):
        cases += synthetic_cases()[: args.limit]
    if args.ids:
        wanted = {i.strip() for i in args.ids.split(",") if i.strip()}
        cases = [c for c in cases if c["id"] in wanted]

    if args.answers:
        stored = json.loads(args.answers.read_text(encoding="utf-8"))
        scored = run(cases, lambda case: stored.get(case["id"]), log=lambda _: None)
    else:
        if args.url:
            respond = http_respond(args.url, args.style)
        elif args.pipeline:
            module, _, name = args.pipeline.partition(":")
            respond = getattr(importlib.import_module(module), name)
        else:
            from src.answer import respond_for_eval

            def respond(text, language, history=None):
                return respond_for_eval(text, language, history, style=args.style)
        scored = run(cases, lambda case: respond(case["input"], case.get("language"), *([h] if (h := _history(case)) else [])))

    print()
    print(to_markdown_report(scored))
    if report := dialect_report(scored):
        print()
        print(report)
    if report := timing_report(scored):
        print()
        print(report)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        payload = {"cases": scored, "records": getattr(run, "records", {})}
        args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
