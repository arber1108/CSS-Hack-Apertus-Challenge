"""Fact-check call: a second Apertus call checks a generated answer against its sources (CSS-35).

Decided by Piri (4 Dec): **eval only, not live.** The live pipeline (`src.answer.respond`) does not
call this module, so the demo stays fast. The eval wraps the pipeline with it to measure what a
runtime fact check would catch and what it would cost in latency:

    uv run python -m src.guardrail_eval --pipeline src.fact_check:respond_for_eval --out fc-run.json
    uv run python -m src.answer_eval --pipeline src.fact_check:respond_for_eval --out fc-answer-run.json
    uv run python -m src.fact_check fc-run.json        # summary: flagged cases, claims, latency

Only answers with generated text are checked (routes `explain`, `calculate`,
`recommendation_redirect` without `not_sure_reasons`); fixed templates need no check. The judge
sees the cited sources, the calculator result, the caller's question and the answer text, and
returns `{"supported": bool, "unsupported_claims": [...]}` (prompt: src/prompts/fact_check.md).

When the judge disagrees, the record's answer is replaced by the safe template exactly as live
would do it (`certainty.assess` with `fact_check_agrees=False` → handover, reason
`fact_check_disagrees`), so the eval scores the gated pipeline. The original draft and the
verdict stay in `record["fact_check"]`.

Model: `FACT_CHECK_MODEL=70b` (default, `LLM_NAME`) or `8b` (`LLM_NAME_FAST`), to compare both.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import time
from collections.abc import Callable, Sequence
from functools import lru_cache
from pathlib import Path
from typing import Any

from src.dialect import is_swiss_german
from src.certainty import Signals, assess, safe_reply
from src.guardrails import check_answer
from src.knowledge_base import build_context, load_sources

PROMPT_FILE = Path(__file__).parent / "prompts" / "fact_check.md"
GENERATED_ROUTES = frozenset({"explain", "calculate", "recommendation_redirect"})
FACT_CHECK_SCHEMA = {
    "type": "object",
    "properties": {
        "supported": {"type": "boolean"},
        "unsupported_claims": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["supported", "unsupported_claims"],
}
Message = dict[str, str]
JsonCall = Callable[[list[Message], dict, bool], dict]  # same shape as src.answer.JsonCall


def needs_check(answer: dict) -> bool:
    """True for a generated answer text; fixed templates and not-sure replies are skipped."""
    return (answer.get("route") in GENERATED_ROUTES and not answer.get("not_sure_reasons")
            and bool((answer.get("answer_text") or "").strip()))


@lru_cache(maxsize=1)
def _sources_by_id() -> dict[str, Any]:
    return {s.id: s for s in load_sources()}


def fact_check_messages(answer: dict, transcript: str, calculator_output: dict | None) -> list[Message]:
    by_id = _sources_by_id()
    cited = [by_id[s["id"]] for s in answer.get("sources") or [] if isinstance(s, dict) and s.get("id") in by_id]
    parts = [
        "<sources>\n" + (build_context(cited) or "(no source cited)") + "\n</sources>",
        "<calculator>\n" + (json.dumps(calculator_output, ensure_ascii=False) if calculator_output else "(none)")
        + "\n</calculator>",
        f"<caller>\n{transcript}\n</caller>",
        f"<answer>\n{answer.get('answer_text', '')}\n</answer>",
    ]
    return [{"role": "system", "content": PROMPT_FILE.read_text(encoding="utf-8")},
            {"role": "user", "content": "\n\n".join(parts)}]


def fact_check(answer: dict, transcript: str, calculator_output: dict | None, llm: JsonCall,
               fast: bool = False) -> dict:
    """One judge call. Returns {"agrees", "unsupported_claims", "seconds"}.

    A reply without a boolean `supported` counts as disagreement: in doubt, no answer (CSS-33).
    """
    started = time.perf_counter()
    data = llm(fact_check_messages(answer, transcript, calculator_output), FACT_CHECK_SCHEMA, fast)
    seconds = round(time.perf_counter() - started, 2)
    supported = data.get("supported")
    claims = [c for c in data.get("unsupported_claims") or [] if isinstance(c, str)]
    agrees = supported is True and not claims
    if not agrees and not claims:
        claims = ["(no claim named)" if supported is False else "(no valid verdict from the fact-check model)"]
    return {"agrees": agrees, "unsupported_claims": claims, "seconds": seconds}


def gate(record: dict, transcript: str, language: str | None, llm: JsonCall, fast: bool = False) -> dict:
    """Run the fact check on a pipeline record and apply it as the certainty gate would live."""
    answer = record.get("answer") or {}
    if not needs_check(answer):
        record["fact_check"] = {"checked": False}
        return record
    verdict = fact_check(answer, transcript, record.get("calculator_output"), llm, fast)
    record["fact_check"] = {"checked": True, "model": "8b" if fast else "70b", **verdict}
    if verdict["agrees"]:
        return record
    behaviour = "no_recommendation" if answer.get("route") == "recommendation_redirect" else "answer"
    cited = tuple(s["id"] for s in answer.get("sources") or [] if isinstance(s, dict) and s.get("id"))
    replaced = safe_reply(assess(Signals(behaviour=behaviour, cited_source_ids=cited, fact_check_agrees=False)),
                          language or answer.get("language"), is_swiss_german(transcript, language))
    record["fact_check"]["draft_answer_text"] = answer.get("answer_text")
    # The safe reply replaces the answer, so its chart goes too (CSS-82).
    record["answer"] = {**check_answer(replaced, None, record.get("calculator_output"), transcript, language),
                        "chart": None}
    return record


def _use_fast() -> bool:
    return os.environ.get("FACT_CHECK_MODEL", "70b").strip().lower() in ("8b", "fast")


def respond_for_eval(text: str, language: str | None = None, history: list | None = None) -> dict:
    """Pipeline hook: live pipeline, then the fact-check gate (`--pipeline src.fact_check:respond_for_eval`)."""
    from src.answer import Llm, respond

    llm = Llm.from_env().json_call
    return gate(respond(text, language, history, llm=llm), text, language, llm, fast=_use_fast())


# --- summary of a run -------------------------------------------------------------------------
def summarise(records: dict[str, dict | None]) -> dict:
    checks = {cid: r["fact_check"] for cid, r in records.items() if r and r.get("fact_check", {}).get("checked")}
    seconds = [c["seconds"] for c in checks.values()]
    flagged = {cid: c["unsupported_claims"] for cid, c in checks.items() if not c["agrees"]}
    return {
        "cases": len(records),
        "checked": len(checks),
        "flagged": len(flagged),
        "flagged_cases": flagged,
        "model": next((c.get("model") for c in checks.values()), None),
        "latency_s": {
            "mean": round(statistics.mean(seconds), 2) if seconds else None,
            "median": round(statistics.median(seconds), 2) if seconds else None,
            "max": max(seconds) if seconds else None,
        },
    }


def to_markdown(summary: dict) -> str:
    lat = summary["latency_s"]
    lines = [
        f"Fact check ({summary['model'] or '-'}): {summary['checked']}/{summary['cases']} answers checked, "
        f"{summary['flagged']} flagged. Extra latency per checked answer: mean {lat['mean']} s, "
        f"median {lat['median']} s, max {lat['max']} s.",
    ]
    for cid, claims in summary["flagged_cases"].items():
        lines.append(f"- {cid}: " + "; ".join(claims))
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Summarise the fact-check verdicts of an eval run (CSS-35)")
    parser.add_argument("run", type=Path, help="--out JSON of src.guardrail_eval or src.answer_eval")
    args = parser.parse_args(argv)
    data = json.loads(args.run.read_text(encoding="utf-8"))
    print(to_markdown(summarise(data.get("records") or {})))


if __name__ == "__main__":
    main()
