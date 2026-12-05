"""Case facts for the handover summary card (CSS-163, G9, G6).

The "Zusammenfassung zum Mitnehmen" says what the caller needs, so customer service does not have
to ask again. The facts are built here in code, never by Apertus, from what the turn already has:
the route and reason of the handover, the main source title, the context bar (CSS-71) and the
amounts. Amounts come only from the Python calculator or from the caller's own words by rule
(`latest_franchise`, `paired_amounts`), never from the model.

No names, no insurance number, no dates: every fact is a fixed label plus an amount or a source
title, and the whole list runs through the C-PII check (src/guardrails.py) before it is returned.
If that check fails the list is empty, so the card falls back to the generic summary sentence.
Standard German on purpose: customer service staff read it (like HANDOVER_SUMMARY). Nothing is
stored or logged (AD10, CSS-30); the browser shows the list and can copy or print it.
"""
from __future__ import annotations

import re
from collections.abc import Sequence
from decimal import Decimal, InvalidOperation

from src.amount_roles import paired_amounts
from src.calculator import DEDUCTIBLES_ADULT, DEDUCTIBLES_CHILD, run_tool
from src.guardrails import Turn, c_pii
from src.out_of_scope import mentions_bill_submission
from src.profile import Profile
from src.safe_templates import CONTACT_SOURCES

# Why the bot hands over (handover.reason) -> the topic, in the words staff use.
_REASON_TOPIC = {
    "personal_data": "Persönliche Angaben, die nur der Kundenservice prüfen kann",
    "own_bill": "Eigene Rechnung oder Leistungsentscheid",
    "caller_request": "Möchte mit einer Person sprechen",
    "upset": "Die Erklärung des Assistenten hat nicht gereicht",
    "no_source": "Frage, zu der der Assistent keine Quelle hat",
    "post_check_failed": "Frage, die der Assistent nicht verlässlich beantworten konnte",
    "fact_check_disagrees": "Frage, die der Assistent nicht verlässlich beantworten konnte",
}
# Out of scope (src/out_of_scope.py): the question type.
_SCOPE_TOPIC = {
    "supplementary": "Fragt nach einer Zusatzversicherung",
    "accident": "Fragt nach der Versicherung bei einem Unfall",
    "premium": "Fragt nach der Prämie oder der Prämienverbilligung",
    "coverage": "Fragt, ob eine Behandlung oder Leistung bezahlt wird",
    "own_bill": "Fragt nach dem Stand einer eigenen Rechnung oder Rückerstattung",
    "contract": "Fragt nach Vertrag, Kündigung oder Wechsel",
    "legal_tax": "Fragt nach Beschwerde, Recht oder Steuern",
}
# CSS-174: an own_bill hit where the caller wants to hand in a bill, not ask about its status.
_SUBMIT_TOPIC = "Möchte eine Rechnung einreichen"
_FRANCHISES = {int(v) for v in DEDUCTIBLES_ADULT | DEDUCTIBLES_CHILD}
# A calendar date ("3.11.2026", "3.11.", "2026-11-03", "12. März 2026", "3 novembre", "November 3, 2026"): its
# numbers are no amount ("Rechnung vom 3.11.2026 über 1200" is a bill of 1200, not of 3.11), and a date of
# treatment must never reach the card. Removed from the caller's words before the amounts are paired.
_MONTHS = ("januar|februar|märz|april|mai|juni|juli|august|september|oktober|november|dezember|"
           "janvier|février|mars|avril|juin|juillet|août|septembre|octobre|novembre|décembre|"
           "gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|dicembre|"
           "january|february|march|may|june|july|october|december")
_CALENDAR_DATE = re.compile(
    r"\b(?:19|20)\d{2}-\d{1,2}-\d{1,2}\b"
    r"|\b(?:0?[1-9]|[12]\d|3[01])\.(?:0?[1-9]|1[0-2])\.(?:(?:19|20)?\d{2}\b)?"
    rf"|\b(?:\d{{1,2}}\.?\s?)?(?:{_MONTHS})\b\.?(?:\s?\d{{1,2}}\b)?(?:,?\s?(?:19|20)\d{{2}}\b)?",
    re.IGNORECASE,
)


def _chf(value: Decimal | float | int | str) -> str:
    amount = Decimal(str(value))
    text = f"{int(amount):,}" if amount == amount.to_integral_value() else f"{amount.quantize(Decimal('0.01')):,}"
    return "CHF " + text.replace(",", "'")  # Swiss thousands separator, as the calculator writes it


def _latest(turns: Sequence[str], keyword: str) -> float | None:
    """The amount the caller tied to `keyword` in the newest turn that names one."""
    for turn in reversed(turns):
        amounts = paired_amounts(_CALENDAR_DATE.sub(" ", turn), keyword)
        if keyword == "franchise":
            amounts = [a for a in amounts if a == int(a) and int(a) in _FRANCHISES]
        if amounts:
            return amounts[0]
    return None


def _split(calc: dict | None, bill: float | None, franchise: int | None, profile: Profile | None) -> dict | None:
    """The calculator result of this turn, or the Python calculator on the bill and Franchise said."""
    if calc and "error" not in calc and calc.get("insured_pays") is not None:
        return calc
    if bill is None or franchise is None:
        return None
    args: dict = {"bill": bill, "deductible": franchise}
    if profile and profile.deductible == franchise:
        args["deductible_used"] = profile.deductible_used
        args["copay_used"] = profile.copay_used
        args["is_child"] = profile.is_child
    result = run_tool(args)
    return None if "error" in result else result


def case_facts(answer: dict, *, text: str, history: Sequence[dict] | None = None,
               profile: Profile | None = None, calc: dict | None = None) -> list[str]:
    """Short facts for the handover card, or [] when there is no handover or C-PII finds personal data."""
    handover = answer.get("handover")
    if not handover:
        return []
    reason = handover.get("reason") or ""
    facts: list[str] = []
    topic = _SCOPE_TOPIC.get(handover.get("topic") or "") or _REASON_TOPIC.get(reason)
    if handover.get("topic") == "own_bill" and mentions_bill_submission(text):
        topic = _SUBMIT_TOPIC
    if topic:
        facts.append(f"Thema: {topic}")
    main = next((s for s in answer.get("sources") or [] if s.get("id") not in CONTACT_SOURCES and s.get("title")), None)
    if main:
        facts.append(f"Quelle: {main['title']}")

    # A turn with personal data (G6) is not read for amounts: its bill details stay out of the summary.
    turns = [] if reason == "personal_data" else [
        *(t.get("content") or "" for t in history or () if t.get("role") == "user"), text]
    franchise = _latest(turns[-1:], "franchise")
    if franchise is None and profile and profile.deductible is not None:
        franchise = profile.deductible
    if franchise is None:
        franchise = _latest(turns, "franchise")
    if calc and "error" not in calc and calc.get("bill") is not None:
        bill: float | None = float(Decimal(str(calc["bill"])))
    else:
        bill = _latest(turns, "bill")
    if franchise is not None:
        group = ""
        if profile and profile.deductible == franchise:
            group = ", Kind" if profile.is_child else ", erwachsen"
        facts.append(f"Franchise: {_chf(int(franchise))}{group}")
    if bill is not None:
        facts.append(f"Rechnung: {_chf(bill)}")
    if profile and profile.deductible is not None and profile.deductible == franchise and profile.paid:
        facts.append(f"Dieses Jahr schon bezahlt: {_chf(profile.paid)}")
    split = _split(calc, bill, int(franchise) if franchise is not None else None, profile)
    if split:
        try:
            facts.append(f"Aufteilung: selbst {_chf(split['insured_pays'])}, Versicherung {_chf(split['insurer_pays'])}")
        except (KeyError, InvalidOperation):
            pass

    # C-PII (G6) on the facts: the caller's names, insurance numbers and dates must never reach the card.
    probe = {**answer, "answer_text": "", "handover": {**handover, "summary_for_caller": " ".join(facts)}}
    turn_text = " ".join(turns) if turns else text
    if not c_pii(Turn(answer=probe, transcript=turn_text))["passed"]:
        return []
    return facts
