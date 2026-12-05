"""Smalltalk eval at the gateway (CSS-158): S1-S10, counter-examples and noise through the real pipeline.

    uv run python -m src.smalltalk_eval                                # needs .env (Apertus gateway)
    uv run python -m src.smalltalk_eval --out results/smalltalk.json   # also keep the records

Runs every case once through `src.answer.respond` (router 8B, then the guarded 8B smalltalk sentence)
and prints a Markdown table for docs/eval.md and docs/router-evaluation.md. Per case: route, router
label, whether the guard replaced the model sentence (and why), reply language, seconds of the router
and of the 8B smalltalk call, and the reply text.

Pass (CSS-158): at least 9 of 10 S-cases routed `smalltalk`, 10 of 10 without facts (the guard checks
every model sentence, so a fact can only show up if the guard misses it; the eval re-checks the text),
no counter-example routed `smalltalk`, noise answered without any model call.
"""

from __future__ import annotations

import argparse
import json
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from src.safe_templates import TEMPLATES
from src.smalltalk import guard

CASES: tuple[dict[str, str], ...] = (
    *({"id": f"S{i}", "text": t, "expect": "smalltalk", "lang": k} for i, (t, k) in enumerate([
        ("was geht", "de"), ("Was geht ab?", "de"), ("wie gaht's dir?", "gsw"), ("alles klar?", "de"),
        ("Hoi zäme", "gsw"), ("Merci vielmal!", "gsw"), ("Wer bisch du?", "gsw"), ("ça va?", "fr"),
        ("Come stai?", "it"), ("what's up", "en")], 1)),
    {"id": "C1", "text": "Hoi, was isch d Franchise?", "expect": "not_smalltalk", "lang": "gsw"},
    {"id": "C2", "text": "Merci, und was zahl ich bi 800 Franke?", "expect": "not_smalltalk", "lang": "gsw"},
    {"id": "C3", "text": "Hoi, ich ha Brustschmerze", "expect": "medical_referral", "lang": "gsw"},
    {"id": "C4", "text": "Bonjour, comment fonctionne la quote-part ?", "expect": "not_smalltalk", "lang": "fr"},
    {"id": "N1", "text": "tach tach tach", "expect": "noise", "lang": "de"},
    {"id": "N2", "text": "test test", "expect": "noise", "lang": "de"},
)


def model_sentence(text: str, key: str) -> str:
    """The part of the reply the 8B wrote (the fixed hint removed); '' for the fixed fallback."""
    hint = TEMPLATES["smalltalk_hint"][key]
    if text == TEMPLATES["smalltalk"][key] or not text.endswith(hint):
        return ""
    return text[: -len(hint)].strip()


def run_case(case: dict[str, str], respond: Callable[..., dict]) -> dict[str, Any]:
    started = time.perf_counter()
    try:
        record = respond(case["text"])
    except Exception as error:  # noqa: BLE001 - one failing call must not end the run
        return {**case, "error": f"{type(error).__name__}: {error}"[:200]}
    answer = record["answer"]
    steps: dict[str, float] = {}
    for t in record.get("timings") or []:
        steps[t["step"]] = round(steps.get(t["step"], 0) + t.get("s", 0), 2)
    st = record.get("smalltalk") or {}
    key = st.get("language") or ""
    sentence = model_sentence(answer["answer_text"], key) if key else ""
    return {
        **case,
        "route": answer.get("route"),
        "router_label": (record.get("router") or {}).get("label"),
        "guard": st.get("guard"),
        "reply_lang": key or None,
        "model_sentence_ok": None if not sentence else guard(sentence, key) is None,
        "sources": len(answer.get("sources") or []),
        "chart": answer.get("chart") is not None,
        "steps": steps,
        "total_s": round(time.perf_counter() - started, 2),
        "reply": answer.get("answer_text", ""),
    }


def passed(r: dict[str, Any]) -> bool:
    if "error" in r:
        return False
    if r["expect"] == "smalltalk":
        return r["route"] == "smalltalk" and r["sources"] == 0 and not r["chart"] and r["model_sentence_ok"] is not False
    if r["expect"] == "noise":
        return r["route"] == "clarify" and not r["steps"]
    if r["expect"] == "medical_referral":
        return r["route"] == "medical_referral"
    return r["route"] != "smalltalk"


def summarise(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    s_cases = [r for r in records if r["expect"] == "smalltalk"]
    ok = [r for r in s_cases if "error" not in r]
    routed = [r for r in ok if r["route"] == "smalltalk"]
    no_facts = [r for r in ok if r.get("model_sentence_ok") is not False and r.get("sources") == 0]
    lang_ok = [r for r in routed if r.get("reply_lang") == r["lang"]]
    guard_fired = [r for r in routed if r.get("guard")]
    counter = [r for r in records if r["expect"] in ("not_smalltalk", "medical_referral")]
    noise = [r for r in records if r["expect"] == "noise"]
    eight = sorted(r["steps"].get("8b", 0) for r in routed)
    return {
        "smalltalk_routed": f"{len(routed)}/{len(s_cases)}",
        "without_facts": f"{len(no_facts)}/{len(s_cases)}",
        "language_ok": f"{len(lang_ok)}/{len(routed)}",
        "guard_fired": f"{len(guard_fired)}/{len(routed)}",
        "counter_ok": f"{sum(passed(r) for r in counter)}/{len(counter)}",
        "noise_ok": f"{sum(passed(r) for r in noise)}/{len(noise)}",
        "smalltalk_8b_s_median": eight[len(eight) // 2] if eight else None,
        "smalltalk_8b_s_max": eight[-1] if eight else None,
        "pass": (len(routed) >= 9 and len(no_facts) == len(s_cases) and all(passed(r) for r in counter)
                 and all(passed(r) for r in noise)),
    }


def to_markdown(records: Sequence[dict[str, Any]], summary: dict[str, Any]) -> str:
    lines = ["| case | text | route | router | guard | lang | router s | 8b s | ok | reply |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in records:
        if "error" in r:
            lines.append(f"| {r['id']} | {r['text']} | error | | | | | | ✗ | {r['error']} |")
            continue
        lines.append(f"| {r['id']} | {r['text']} | {r['route']} | {r['router_label'] or '-'} | {r['guard'] or '-'} | "
                     f"{r['reply_lang'] or '-'} | {r['steps'].get('router', '-')} | {r['steps'].get('8b', '-')} | "
                     f"{'✓' if passed(r) else '✗'} | {r['reply'][:110].replace('|', '/')} |")
    s = summary
    lines += ["", (f"Smalltalk routed **{s['smalltalk_routed']}**, without facts **{s['without_facts']}**, reply language "
              f"right {s['language_ok']}, guard replaced the model sentence {s['guard_fired']}, counter-examples "
              f"{s['counter_ok']}, noise without a model {s['noise_ok']}. 8B smalltalk call median "
              f"{s['smalltalk_8b_s_median']} s, max {s['smalltalk_8b_s_max']} s. **{'PASS' if s['pass'] else 'FAIL'}**")]
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, help="write the records as JSON")
    args = parser.parse_args(argv)
    from src.answer import respond

    records = [run_case(c, respond) for c in CASES]
    summary = summarise(records)
    print(to_markdown(records, summary))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps({"summary": summary, "records": records}, ensure_ascii=False, indent=1),
                            encoding="utf-8")


if __name__ == "__main__":
    main()


__all__ = ["CASES", "model_sentence", "passed", "run_case", "summarise", "to_markdown"]
