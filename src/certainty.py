"""Answer or no answer: the single place that decides whether the bot is sure (CSS-33).

Team decision (4 Dec): every answer is 100 % correct or there is no answer. Correctness comes
before completeness, completeness before friendliness. The bot counts as "not sure" when any
condition below holds (docs/guardrails.md, "When the bot counts as not sure"); it then says a
fixed template from src/safe_templates.py instead of the generated text:

| Reason | Condition | Behaviour |
|---|---|---|
| `router_unsure` | the router abstained (low confidence or small margin, CSS-20/21) | `clarify` |
| `calculator_input` | the calculator returned an error (missing or invalid input) | `clarify` |
| `no_source` | the model said the sources do not cover the question, or cited no valid source | `handover` |
| `post_check_failed` | the post-checks (CSS-44) failed on two attempts | `handover` |
| `fact_check_disagrees` | a fact-check call (CSS-35, optional) disagrees | `handover` |

The prompt holds the retrieved pieces, or the full context when retrieval is off (src/answer.py,
arc42 AD11). "No source" is detected from the answer itself: `not_covered` from the model (prompt block
src/prompts/answer_correctness.md) or no cited ID that exists in src/knowledge/index.json.

This module only decides. It calls no model and does not run the checks itself: the router
result comes from src/router, the check results from CSS-44.

    verdict = assess(Signals(behaviour="answer", cited_source_ids=("bag-kostenbeteiligung",)))
    if not verdict.certain:
        reply = safe_reply(verdict, language="de-CH-BS")
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from src.safe_templates import CONTACT_SOURCES, HANDOVER_CONTACT, HANDOVER_SUMMARY, base_language, source_language, template
from src.sources import cite

INDEX_FILE = Path(__file__).parent / "knowledge" / "index.json"
CORRECTNESS_PROMPT_FILE = Path(__file__).parent / "prompts" / "answer_correctness.md"

# Behaviours whose text states facts from the sources and therefore needs a cited source.
FACTUAL_BEHAVIOURS = frozenset({"answer", "no_recommendation"})
MAX_POST_CHECK_FAILURES = 2  # one regeneration, then the template (guardrails.md L4)


class Reason(str, Enum):
    ROUTER_UNSURE = "router_unsure"
    CALCULATOR_INPUT = "calculator_input"
    NO_SOURCE = "no_source"
    POST_CHECK_FAILED = "post_check_failed"
    FACT_CHECK_DISAGREES = "fact_check_disagrees"


# Highest priority first. The first reason that holds picks the behaviour and the template.
_OUTCOME: dict[Reason, tuple[str, str]] = {
    Reason.ROUTER_UNSURE: ("clarify", "clarify_unclear"),
    Reason.CALCULATOR_INPUT: ("clarify", "clarify_amounts"),
    Reason.NO_SOURCE: ("handover", "handover"),
    Reason.POST_CHECK_FAILED: ("handover", "handover"),
    Reason.FACT_CHECK_DISAGREES: ("handover", "handover"),
}

# Rule ID per reason, for `guardrails_triggered` in the answer JSON (stage-2 §6).
_RULE: dict[Reason, str] = {
    Reason.ROUTER_UNSURE: "G10",
    Reason.CALCULATOR_INPUT: "G10",
    Reason.NO_SOURCE: "G3",
    Reason.POST_CHECK_FAILED: "G3",
    Reason.FACT_CHECK_DISAGREES: "G3",
}


@dataclass(frozen=True)
class Signals:
    """Everything the flow knows about one turn when the draft answer is ready."""

    behaviour: str  # proposed behaviour: answer, clarify, no_recommendation, handover, medical_referral
    router_abstained: bool = False  # RouterResult.abstain from src/router
    cited_source_ids: tuple[str, ...] = ()  # source IDs the draft cites
    not_covered: bool = False  # the model said the sources do not answer the question
    calculator_result: dict | None = None  # output of calculator.run_tool, None if not called
    post_check_failures: int = 0  # failed attempts so far (CSS-44)
    fact_check_agrees: bool | None = None  # None: no fact-check call (CSS-35)


@dataclass(frozen=True)
class Verdict:
    certain: bool
    behaviour: str  # the behaviour to show: the proposed one if certain, else clarify/handover
    reasons: tuple[Reason, ...] = ()  # every condition that held, highest priority first
    template: str | None = None  # key in safe_templates.TEMPLATES, None if certain
    guardrails_triggered: tuple[str, ...] = field(default_factory=tuple)


def known_source_ids(index_file: Path = INDEX_FILE) -> frozenset[str]:
    return frozenset(entry["id"] for entry in json.loads(index_file.read_text(encoding="utf-8")))


def correctness_prompt() -> str:
    """Prompt block for the answer call; put it first in the system prompt."""
    return CORRECTNESS_PROMPT_FILE.read_text(encoding="utf-8")


def assess(signals: Signals, valid_ids: frozenset[str] | None = None) -> Verdict:
    """Decide whether the draft may be shown. Pure function, no model call."""
    valid_ids = known_source_ids() if valid_ids is None else valid_ids
    reasons: list[Reason] = []

    if signals.router_abstained:
        reasons.append(Reason.ROUTER_UNSURE)
    if signals.calculator_result is not None and "error" in signals.calculator_result:
        reasons.append(Reason.CALCULATOR_INPUT)
    if signals.behaviour in FACTUAL_BEHAVIOURS:
        cited_valid = [s for s in signals.cited_source_ids if s in valid_ids]
        if signals.not_covered or not cited_valid:
            reasons.append(Reason.NO_SOURCE)
    if signals.post_check_failures >= MAX_POST_CHECK_FAILURES:
        reasons.append(Reason.POST_CHECK_FAILED)
    if signals.fact_check_agrees is False:
        reasons.append(Reason.FACT_CHECK_DISAGREES)

    if not reasons:
        return Verdict(certain=True, behaviour=signals.behaviour)
    behaviour, key = _OUTCOME[reasons[0]]
    rules = tuple(dict.fromkeys(_RULE[r] for r in reasons))
    return Verdict(False, behaviour, tuple(reasons), key, rules)


def safe_reply(verdict: Verdict, language: str | None, dialect: bool = False) -> dict:
    """Answer JSON (stage-2 §6) with the fixed template instead of a generated text.

    `dialect=True`: the caller writes Swiss German, the template comes in Swiss German (CSS-92)."""
    if verdict.certain or verdict.template is None:
        raise ValueError("safe_reply is only for a verdict that is not certain")
    lang = base_language(language)
    handover = None
    if verdict.behaviour == "handover":
        handover = {
            "summary_for_caller": HANDOVER_SUMMARY[lang],
            "contact": HANDOVER_CONTACT,
            "reason": verdict.reasons[0].value,
        }
    sources = [] if verdict.behaviour == "clarify" else [_contact_source(lang)]
    return {
        "route": verdict.behaviour,
        "language": language or "de",
        "answer_text": template(verdict.template, lang, dialect),
        "calculation": [],
        "assumptions": [],
        "sources": sources,
        "uncertainty": None,
        "handover": handover,
        "guardrails_triggered": list(verdict.guardrails_triggered),
        "not_sure_reasons": [r.value for r in verdict.reasons],
    }


def _contact_source(lang: str) -> dict:
    wanted = dict(zip(("de", "fr", "it"), CONTACT_SOURCES))[source_language(lang)]
    return cite([wanted], INDEX_FILE)[0]
