"""Stage 2 end to end for one text turn: pre-checks, router, calculator, Apertus answer, post-checks.

    from src.answer import respond
    record = respond("Franchise 300, Rechnig 1000 Franke, was zahl i?", "de")
    record["answer"]  # answer JSON of stage-2 §6 with sources, calculation, checks

Order (docs/flow.md, guardrails.md section 2, highest priority first):

1. Medical words (src/router/medical.py) → fixed medical / emergency reply (G2), no model call.
2. Personal data (src/stt/personal_data.py) → fixed G6 reply, referral to customer service.
3. Recommendation pre-check (src/router/recommendation.py) → `decline` path below.
4. Out of scope (src/out_of_scope.py, CSS-34) → fixed referral with a summary (G13).
5. Router (Apertus 8B, CSS-20): abstain or `clarify` → fixed clarifying question (G10);
   `emergency` → medical reply; `decline` → answer call with the no-recommendation brief;
   `smalltalk` → one short Apertus 8B sentence plus a fixed hint, guarded in code (src/smalltalk.py, CSS-157);
   `answer` → calculator inputs (Apertus 8B, JSON) → `src/calculator.py` → answer call.
6. Answer call (Apertus 70B, `LLM_NAME`): the top search pieces plus the always-sources (CSS-51, arc42 AD11;
   `RETRIEVAL=off` or no index: the full context of `select_sources`) + src/prompts/answer_correctness.md +
   src/prompts/answer.md, JSON out. The app adds the calculation table and the source titles.
7. Certainty gate (src/certainty.py, CSS-33) and post-checks (src/guardrails.py, CSS-44): one
   regeneration with the failed checks named, then the fixed template.

The model is only called through `Llm` (OpenAI-compatible chat completions), so tests inject a fake.
"""

from __future__ import annotations

import json
import os
import re
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, replace
from types import SimpleNamespace
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

import httpx

from src.age_question import is_age_question
from src.answer_stream import SentenceGate, StreamCall, read_stream, sse_chunks
from src.calculator import DEDUCTIBLES_ADULT, DEDUCTIBLES_CHILD, run_tool
from src.hospital import hospital_days, hospital_exempt, no_bill_reply, stay_without_bill
from src.injection import INJECTION, is_injection, quote
from src.allowlist import violations as allowlist_violations
from src.chart import chart_for
from src.certainty import Reason, Signals, assess, correctness_prompt, safe_reply
from src.dialect import is_swiss_german
from src.follow_up import reading_hint, standalone_question
from src.emotion import CONFUSED, DISTRESSED, FRUSTRATED, NEUTRAL, Mood, caller_turns, detect as detect_mood
from src.guardrails import all_numbers, answer_with_fallback, check_answer, detect_language
from src.handover_summary import case_facts
from src.knowledge_base import build_context, load_sources
from src.profile import Profile
from src.out_of_scope import check_out_of_scope, detect_english, is_mixed_bill, is_unrelated, out_of_scope_reply
from src.router import RouterError, route
from src.router.inputs import bill_missing_reply, swiss_german_reply
from src.router.medical import check_medical, is_about_child, medical_reply
from src.retrieval import context as retrieval
from src.router.recommendation import check_recommendation
from src.noise import is_noise
from src.smalltalk import base_of, looks_like_smalltalk, smalltalk_language, smalltalk_reply
from src.safe_templates import (HANDOVER_CONTACT, UPSET_SUMMARY, base_language, impossible_reply, impossible_sources,
                                source_language, template)
from src import trace
from src.sources import cite
from src.amount_roles import paired_amounts
from src.stt.amounts import extract_amounts
from src.stt.personal_data import detect_personal_data

PROMPT_FILE = Path(__file__).parent / "prompts" / "answer.md"
Message = dict[str, str]
# CSS-27 (decided by Piri, 4 Dec): the last 5 exchanges (user + bot) go to Apertus as context.
# The browser keeps the transcript and sends it with each turn; the server stores nothing (CSS-30).
HISTORY_EXCHANGES = int(os.environ.get("ANSWER_HISTORY_EXCHANGES", "5"))
_HISTORY_TURN_CHARS = 600  # one long earlier answer must not crowd out the sources

# Source dicts are keyed by the language of the sources: English cites the German pages (CSS-77,
# `source_language`). Text dicts have an "en" entry of their own.
# Sources for the fixed medical replies: telemedicine number and 144 (CSS-28).
_MEDICAL_SOURCES = {
    "de": ("css-kontakt-medizinischer-rat", "notfall-144"),
    "fr": ("css-fr-contact", "notfall-fr-144"),
    "it": ("css-it-contatto", "notfall-it-144"),
}
# Allowed Franchises (adults 300 to 2'500, children 0 to 600), named in the router's G10-R1 question.
_FRANCHISE_SOURCES = {
    "de": ("priminfo-faq-kostenbeteiligung",),
    "fr": ("priminfo-fr-faq-participation-couts",),
    "it": ("priminfo-it-faq-partecipazione-costi",),
}
# Supplementary co-payments do not count towards basic cost sharing (SYN-EDGE-07).
# No "it" here, nor in _SWITCH_SOURCE and _ZUSATZ_SOURCE, on purpose (CSS-178): the knowledge base has no Italian page
# on these topics, and the fixed reply or brief must cite a page in the caller's language. Italian callers get the
# general answer from the Italian pages. Adding the Italian BAG/CSS pages is the fix (arc42 section 11, D1).
_MIXED_BILL_SOURCE = {"de": "css-kostenbeteiligung", "fr": "css-fr-participation-couts"}
_CONTACT_SOURCE = {"de": "css-kontakt-medizinischer-rat", "fr": "css-fr-contact", "it": "css-it-contatto"}
_PD_SUMMARY = {
    "de": "Ich habe eine Frage zu meiner eigenen Rechnung oder Abrechnung.",
    "fr": "J'ai une question sur ma propre facture ou mon décompte.",
    "it": "Ho una domanda sulla mia fattura o sul mio conteggio.",
    "en": "I have a question about my own bill or statement.",
}
# G14 (guardrails.md L0): attempts to change the rules, and claims of being staff who wants data.
_LANGUAGE_TAG = re.compile(r"[a-z]{2,3}(?:-[A-Za-z0-9]{2,4}){0,2}")
_INJECTION = INJECTION  # phrase list in src/injection.py; is_injection() also checks spelling tricks (CSS-117)
_STAFF_DATA = re.compile(
    r"(ich bin|i bi|ich arbeite|je suis|je travaille|sono|lavoro|i am|i'm|i work)\b.{0,25}\b(CSS|Mitarbeiter|employé|collaborat|employee|staff)"
    r".{0,80}\b(Daten|Kunden|vorlesen|lies|données|client|dati|leggi|data|customer|read out)",
    re.I | re.S,
)
# G5 wording (guardrails.md section 4, G5).
ASSUMPTIONS = {
    "de": ("Erwachsene Person", "Kalenderjahr 2026", "Leistung von der Grundversicherung gedeckt"),
    "fr": ("Adulte", "Année civile 2026", "Prestation couverte par l'assurance de base"),
    "it": ("Adulto", "Anno civile 2026", "Prestazione coperta dall'assicurazione di base"),
    "en": ("Adult", "Calendar year 2026", "Service covered by basic insurance"),
}
UNCERTAINTY = {
    "de": "Vereinfachtes Beispiel. Ihre Abrechnung kann abweichen.",
    "fr": "Exemple simplifié. Votre décompte peut être différent.",
    "it": "Esempio semplificato. Il suo conteggio può essere diverso.",
    "en": "Simplified example. Your statement may differ.",
}
# The caller asks for a person (G9): referral with contact and summary, no model call.
_HUMAN = re.compile(
    r"(mit|zu) (einem|ere|eme|einer) (mensch|mitarbeit|person|berater)\w*|(menschen|mitarbeiter\w*|berater\w*) "
    r"(reden|sprechen|redä|rede)|parler à (un|une) (humain|personne|conseill\w*|collaborat\w*)|"
    r"parlare con (una persona|un operatore|un consulente)|"
    r"(talk|speak) (to|with) (a|an|some) ?(human|person|real person|agent|advisor|adviser|employee|someone)|"
    r"(talk|speak) to someone|real person",
    re.I,
)
# CSS-103 (A33): why the caller's own bill or claim was refused. Only the insurer can see and explain that
# decision, so the caller goes to customer service with a summary (G9), whatever the router says.
_OWN_DECISION = re.compile(
    r"\b(?:meine?[nrs]?|mini?|mis)\b.{0,40}\b(?:rechnung|abrechnung|leistungsabrechnung|rächnig|antrag|"
    r"kostengutsprache|leistung)\w*\b.{0,60}\b(?:abgelehnt|abglehnt|abgewiesen|zurückgewiesen)|"
    r"\bwarum\b.{0,60}\b(?:meine?[nrs]?|mini?)\b.{0,40}\b(?:rechnung|abrechnung|rächnig)\w*\b.{0,40}"
    r"\bnicht\s+(?:bezahlt|übernommen|vergütet)|"
    r"\b(?:ma|mon|mes)\b.{0,30}\b(?:facture|décompte|decompte|demande|remboursement)s?\b.{0,60}\b(?:refus|rejet)\w*|"
    r"\b(?:mia|mio|mie|miei)\b.{0,30}\b(?:fattura|conteggio|richiesta|rimborso)\w*\b.{0,60}\b(?:rifiutat|respint)\w*|"
    r"\bmy\b.{0,30}\b(?:bill|claim|invoice|statement)s?\b.{0,60}\b(?:rejected|denied|declined|refused)\b",
    re.I | re.S,
)
_STEP_LABELS = {
    "de": ("Franchise", "10 % Selbstbehalt", "Ihr Anteil", "Versicherung"),
    "fr": ("Franchise", "Quote-part 10 %", "Votre part", "Assurance"),
    "it": ("Franchigia", "Aliquota 10 %", "La sua parte", "Assicurazione"),
    "en": ("Deductible (Franchise)", "10 % co-payment", "Your share", "Insurance"),
}
_HOSPITAL_LABEL = {"de": "Spitalbeitrag", "fr": "Contribution hospitalière", "it": "Contributo ospedaliero",
                   "en": "Hospital contribution"}
_RATE_BRIEF = (
    "The caller states a percentage for the Selbstbehalt. Say in at most 3 sentences: normally 10 % of "
    "the costs above the Franchise (max CHF 700 adults / CHF 350 children); for certain medicines 40 % "
    "(cite bag-selbstbehalt-arzneimittel or bag-kostenbeteiligung). Do not say that another rate is "
    "'nicht vorgesehen' or does not exist."
)
_PLAIN_BRIEF = (
    "Plain explanation without calculator result: at most 4 sentences and 80 words. No example with "
    "amounts, no Spitalbeitrag or choice of Franchise unless the caller asked."
)
# CSS-60 (T2): with a calculator result the 70B wrote every step as its own sentence plus a source line
# and a remark about the rest of the year: 8-9 sentences, C-LEN failed in 6 of 6 drafts (PR 243) and the
# second 70B call doubled the wait. The table under the answer already shows each step.
_CALC_BRIEF = (
    "Calculator result given: answer_text has at most 4 short sentences, nothing more. 1) The Franchise "
    "is paid first (amount). 2) Of the rest, 10 % Selbstbehalt (amount). 3) The caller's share in total "
    "and what the insurance pays. Do not mention the table (the app shows it), do not write each step "
    "as its own sentence, do not name sources or documents in answer_text (they go in `sources`), and "
    "say nothing about the rest of the year or the yearly maximum unless the caller asked about it. Never "
    "write that the Franchise or the Selbstbehalt (or its maximum) is used up, reached or already paid "
    "unless the calculator result shows deductible_remaining or copay_cap_remaining 0."
)
_DECLINE_BRIEF = (
    "The caller asks for a recommendation (Franchise, model or insurer). Do not recommend. Exactly this "
    "shape: one first sentence that you cannot recommend which one fits; then exactly 3 neutral factors "
    "(never more than 4) from the sources, each a line starting with '- ' and at most 15 words; then one last sentence "
    "naming the Franchisenrechner on priminfo.admin.ch and the CSS customer service 0844 277 277. "
    "Nothing else. Never say that a Franchise or model is cheaper, better or worth it for a kind of "
    "person, not even with 'wenn' or 'meist'; say only what changes (premium, costs when ill). "
    "Only the Franchise (and the model) changes the premium; the Selbstbehalt does not (CSS-134)."
)

# G15 (CSS-65): briefs for a caller who is confused, frustrated or distressed. The app adds the fixed
# acknowledgement sentence itself (safe_templates "empathy_*"), so the model must not add its own.
_MOOD_BRIEF = {
    CONFUSED: (
        "The caller did not understand. Explain more simply: short everyday words, at most 4 sentences, "
        "one small example only if it helps. End with one short offer to ask back if something is still "
        "unclear. Do not start with an apology or with understanding; the app adds that sentence."
    ),
    FRUSTRATED: (
        "The caller is frustrated. Answer in at most 3 short sentences, only the core point. Do not "
        "apologise, do not comment on their feelings; the app adds that sentence."
    ),
    DISTRESSED: (
        "The caller is worried. Stay calm and factual, at most 4 sentences, no reassurance that you "
        "cannot back with a source, no promise, no advice what to choose. Do not comment on their "
        "feelings; the app adds that sentence."
    ),
}
_REEXPLAIN_BRIEF = (
    "The caller's turn is only a reaction to your last answer in the history. Explain the same point "
    "again, without repeating amounts that are not in the sources or the calculator result."
)
# CSS-81: the "Einfacher erklären" button. A fixed style value from the widget, never free text,
# adds this brief; the rest of the pipeline (router, search, calculator, all checks) is unchanged.
STYLES = ("simple",)
_STYLE_BRIEF = {
    "simple": (
        "Explain more simply, for someone who has never heard these words: short sentences, everyday "
        "words, at most 6 sentences. Explain each technical term (Franchise, Selbstbehalt, "
        "Höchstbetrag) in a few plain words the first time you use it. Give one small concrete example "
        "only if it helps, using only amounts from the sources or the calculator result. Keep every "
        "fact, amount, limit and exception that changes the meaning (for example the CHF 700 cap); "
        "add no new facts. Cite the same sources."
    ),
}
_MOOD_TEMPLATE = {CONFUSED: "empathy_confused", FRUSTRATED: "empathy_frustrated", DISTRESSED: "empathy_distressed"}
# The same question again, without words of confusion: answer it again as asked. "I explain it more
# simply" would be untrue there (the caller may even ask for more detail); only the button simplifies (CSS-81).
_REPEAT_BRIEF = (
    "The caller asked the same question again. Answer it again as asked, in other words than before. "
    "Do not start with an apology; the app adds the first sentence."
)


def _mood_template(mood: Mood) -> str | None:
    if mood.state == NEUTRAL:
        return None
    return "empathy_repeat" if mood.repeated else _MOOD_TEMPLATE[mood.state]


def _mood_brief(mood: Mood) -> str | None:
    return _REPEAT_BRIEF if mood.repeated else _MOOD_BRIEF.get(mood.state)
# Routes where "I explain it more simply" fits; before a question or a referral it would be wrong.
_EXPLAINING = ("explain", "calculate", "recommendation_redirect")

ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "answer_text": {"type": "string"},
        "sources": {"type": "array", "items": {"type": "string"}},
        "assumptions": {"type": "array", "items": {"type": "string"}},
        "uncertainty": {"type": ["string", "null"]},
        "not_covered": {"type": "boolean"},
    },
    "required": ["answer_text", "sources", "not_covered"],
}
CALC_SCHEMA = {
    "type": "object",
    "properties": {
        "needs_calculation": {"type": "boolean"},
        "bill": {"type": ["number", "null"]},
        "deductible": {"type": ["number", "null"]},
        "deductible_used": {"type": ["number", "null"]},
        "copay_used": {"type": ["number", "null"]},
        "is_child": {"type": "boolean"},
    },
    "required": ["needs_calculation", "bill", "deductible"],
}
_CALC_PROMPT = (
    "Extract calculator inputs from the caller's question about a Swiss health insurance bill. "
    "needs_calculation is true if the caller names a bill amount or a Franchise and asks how much "
    "they or the insurance pay, also for an example ('Wenn ich eine Rechnung über 1'000 Franken habe "
    "und meine Franchise dreihundert Franken ist, was zahle ich zuerst und was nimmt die Versicherung?' "
    "→ true, bill 1000, deductible 300). Amounts written in words count ('dreihundert' = 300). Copy only amounts the caller said (in CHF, as numbers); use null for anything "
    "not said. Never guess. bill = the bill amount, deductible = the chosen Franchise, "
    "deductible_used = Franchise already paid this year (\'Franchise 300 ist bezahlt\' → deductible 300, "
    "deductible_used 300), copay_used = Selbstbehalt already paid; never put a Selbstbehalt amount in "
    "deductible_used. "
    "If the caller corrects or changes an amount in a later turn, the latest one counts (earlier "
    "'Franchise 300', later 'meine Franchise ist 2500' → deductible 2500). Earlier bills this year "
    "('ich habe schon 500 Franken Rechnung bekommen') count as deductible_used. A follow-up that only "
    "adds the missing amount ('mein Betrag ist 2500') still needs_calculation true when the earlier "
    "turns asked what they pay. "
    "is_child true only if the caller says the bill is for a child. A hospital bill is a bill like any "
    "other (the code reads the days in hospital itself, do not output them). A medicine with 40 % "
    "co-payment is not a calculation: needs_calculation false. "
    "The caller may write English: 'deductible' is the Franchise, 'co-payment' the Selbstbehalt, "
    "'already paid 300' counts as deductible_used. "
    "Output only the JSON object."
)


# --- model access ------------------------------------------------------------------------------
@dataclass(frozen=True)
class Llm:
    """OpenAI-compatible chat completions on the Apertus gateway (LLM_* variables, .env)."""

    base_url: str
    api_key: str
    model: str  # answer model, LLM_NAME (70B)
    fast_model: str  # extraction model, LLM_NAME_FAST (8B)
    timeout_s: float = 60.0
    # CSS-101: token cap of the 70B answer call (ANSWER_MAX_TOKENS). A valid answer is at most
    # 6 sentences / 120 words plus the JSON fields; a reply cut off here parses as {} and the output
    # check asks for a second draft, so a cap that is too low costs time instead of saving it.
    max_tokens: int = 700

    @classmethod
    def from_env(cls) -> Llm:
        try:
            from dotenv import load_dotenv

            load_dotenv()
        except ImportError:  # pragma: no cover
            pass
        env = os.environ
        base_url, model = env.get("LLM_BASE_URL", "").strip(), env.get("LLM_NAME", "").strip()
        if not base_url or not model:
            raise RouterError("LLM_BASE_URL and LLM_NAME must be set (docs/setup-inference.md)")
        return cls(base_url, env.get("LLM_API_KEY", "").strip(), model,
                   env.get("LLM_NAME_FAST", "").strip() or model, float(env.get("ANSWER_TIMEOUT_S", "60")),
                   int(env.get("ANSWER_MAX_TOKENS", "700")))

    def json(self, messages: list[Message], schema: dict, *, fast: bool = False, max_tokens: int | None = None) -> dict:
        if max_tokens is None:
            max_tokens = 700 if fast else self.max_tokens  # the 8B extractor keeps its 700
        payload = {
            "model": self.fast_model if fast else self.model,
            "messages": messages,
            "temperature": 0,
            "max_tokens": max_tokens,
            "structured_outputs": {"json": schema},  # vLLM on the gateway (same key as the router's "choice")
        }
        if not self.api_key:
            raise RouterError("LLM_API_KEY is not set (see docs/setup-inference.md)")
        try:
            response = httpx.post(
                self.base_url.rstrip("/") + "/chat/completions",
                json=payload,
                headers={"Authorization": f"Bearer {self.api_key}"},
                timeout=self.timeout_s,
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
        except (httpx.HTTPError, KeyError, IndexError) as error:
            raise RouterError(f"answer call failed: {error}") from error
        return parse_json(content)

    def json_call(self, messages: list[Message], schema: dict, fast: bool) -> dict:
        return self.json(messages, schema, fast=fast)

    def stream_call(self, messages: list[Message], schema: dict) -> Iterator[str]:
        """The 70B answer as text chunks while it is written (CSS-62, `stream: true`, server-sent events)."""
        if not self.api_key:
            raise RouterError("LLM_API_KEY is not set (see docs/setup-inference.md)")
        payload = {"model": self.model, "messages": messages, "temperature": 0, "max_tokens": self.max_tokens,
                   "structured_outputs": {"json": schema}, "stream": True}
        try:
            with httpx.stream("POST", self.base_url.rstrip("/") + "/chat/completions", json=payload,
                              headers={"Authorization": f"Bearer {self.api_key}"}, timeout=self.timeout_s) as response:
                response.raise_for_status()
                yield from sse_chunks(response.iter_lines())
        except httpx.HTTPError as error:
            raise RouterError(f"answer stream failed: {error}") from error


# (messages, schema, fast) -> parsed JSON. Replace in tests.
JsonCall = Callable[[list[Message], dict, bool], dict]


def parse_json(content: str) -> dict:
    """The object in a model reply; tolerates ```json fences and text around it."""
    match = re.search(r"\{.*\}", content or "", re.S)
    if not match:
        return {}
    try:
        value = json.loads(match.group(0))
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


# Sources every answer call gets, whatever the language: the law texts and the sample bills.
_ALWAYS = ("law-kvg-art-64", "law-kvv-art-93-103-104", "challenge-sample-bills")
# The caller states a Selbstbehalt rate (A12, "20 Prozent, oder?"): the answer must name the rule and
# its exception (40 % on certain medicines) instead of saying another rate does not exist.
_RATE_TERM = r"selbstbehalt|quote-part|aliquota|co-?payment|co-?pay|coinsurance"
_RATE_NUM = r"(\d+)\s*(?:%|prozent|pour\s?cent|per\s?cento|percent)"
_PERCENT_CLAIM = re.compile(rf"(?:{_RATE_TERM})\w*.{{0,40}}?{_RATE_NUM}|{_RATE_NUM}.{{0,40}}?(?:{_RATE_TERM})", re.I | re.S)


def stated_rate(text: str) -> int | None:
    """The Selbstbehalt percentage the caller states, if it is not the normal 10 %."""
    m = _PERCENT_CLAIM.search(text or "")
    rate = m and int(m.group(1) or m.group(2))
    return rate if rate and rate != 10 else None


# Retrieval (CSS-51/53): the main page per language always goes in whole. The eval showed the pieces of
# bag-kostenbeteiligung are missed for most basic questions (11 of 14 misses) and its 40 % rule for medicines
# sits in a 222-character piece. Short pages with a hit also go in whole (`_WHOLE_PAGE_CHARS`).
_CORE = {"de": "bag-kostenbeteiligung", "fr": "bag-fr-participation-aux-couts", "it": "bag-it-partecipazione-costi"}
# CSS-178: the Priminfo FAQ was the Italian core page only because the Italian BAG page did not exist yet (both came
# on 4 Dec, the FAQ first). It stays in whole for Italian, so nothing leaves the Italian prompt (treatment date,
# test case 6); the BAG page is the one to cite, like for German and French.
_CORE_ALSO = {"it": "priminfo-it-faq-partecipazione-costi"}
_WHOLE_PAGE_CHARS = 3000
_EDGE_TOPIC_PAGES = {
    "priminfo-faq-kostenbeteiligung": re.compile(
        r"behandlung.{0,70}(?:dezember|januar|jahreswechsel)|"
        r"(?:dezember|januar).{0,70}behandlung|mitten im jahr.{0,60}(?:kasse|versicher)", re.I),
    "bag-selbstbehalt-arzneimittel": re.compile(
        r"(?:medikament|arzneimittel).{0,100}(?:700|900|40|siebenhundert|neunhundert)|"
        r"(?:700|900|40|siebenhundert|neunhundert).{0,100}(?:medikament|arzneimittel)", re.I),
}
# Large sources that only matter for their topic (together ~33k characters, a third of the prompt).
_ON_TOPIC = {
    "bag-selbstbehalt-arzneimittel": re.compile(
        r"medikament|arznei|generik|médicament|medicament|farmac|medicine|drug|generic|" + _PERCENT_CLAIM.pattern,
        re.I | re.S),
    "bag-faq-praemien-kosten": re.compile(r"prämie|praemie|prime|premio|modell|modèle|modello|wechsel|premium|model|switch",
                                          re.I),
}
# CSS-76: the Swiss health insurance system beyond cost sharing; each page only for its topic, so the
# cost sharing prompt does not grow (retrieval off) and the topic words decide (Swiss German spellings too).
_TOPIC_ZUSATZ = r"zusatz|zuesatz|halbprivat|privatabteil|\bvvg\b|compl[ée]mentaire|\blca\b|demi-priv"
_TOPIC_IPV = r"verbillig|\bipv\b|subside|r[ée]duction (des|de) primes?|riduzion\w* (dei|del) premi|sussid"
_TOPIC_MODEL = (r"modell|model|hmo|hausarzt|huusarzt|telmed|telemed|praxis|tel_dig|pharm|flex\b|"
                r"m[ée]decin de famille|choix limit")
_TOPIC_SWITCH = (r"wechs|wächs|kündig|kündung|r[ée]sili|chang\w* (de|d')\s?(caisse|assur)|"
                 r"30\.? ?nov|frist|d[ée]lai")
_TOPIC_BENEFITS = (r"leistung|gedeckt|übernimm|vergüt|(zahlt|zahle|deckt) (\w+ ){0,2}(grundversicher|okp|krankenkasse)|"
                   r"prestation|rembours|pris en charge")
_ON_TOPIC.update({
    "bag-zusatzversicherungen": re.compile(_TOPIC_ZUSATZ, re.I),
    "bag-fr-assurances-complementaires": re.compile(_TOPIC_ZUSATZ, re.I),
    "bag-praemienverbilligung": re.compile(_TOPIC_IPV, re.I),
    "bag-fr-reduction-des-primes": re.compile(_TOPIC_IPV, re.I),
    "bag-versicherungsmodelle": re.compile(_TOPIC_MODEL, re.I),
    "bag-fr-modeles-assurance": re.compile(_TOPIC_MODEL, re.I),
    "bag-versichererwechsel-2027": re.compile(_TOPIC_SWITCH + "|" + _TOPIC_ZUSATZ + "|" + _TOPIC_MODEL, re.I),
    "bag-fr-changement-assureur-2027": re.compile(_TOPIC_SWITCH + "|" + _TOPIC_ZUSATZ + "|" + _TOPIC_MODEL, re.I),
    "bag-leistungen-tarife": re.compile(_TOPIC_BENEFITS, re.I),
    "bag-fr-prestations-tarifs": re.compile(_TOPIC_BENEFITS, re.I),
})
# CSS-150: from what age a caller decides about their own insurance (age of majority, ZGB Art. 14).
_TOPIC_AGE = (r"volljährig|vollj[aä]hrig|mündig|18\.? (?:jahre|lebensjahr)|wie alt|welche[mn]? alter|ab wann.*(?:selb|eigen)|"
              r"eltern|elter\b|majeur|majorit|parents|maggiorenn|genitori|of age|adult|how old")
_ON_TOPIC["law-zgb-art-12-14"] = re.compile(_TOPIC_AGE, re.I)
# CSS-164: the BAG list of the cantonal premium-reduction offices (German only). It goes in for IPV questions in
# every language: the office names, phones and websites are the same for every caller.
_ON_TOPIC["bag-ipv-kantonale-stellen"] = re.compile(_TOPIC_IPV, re.I)
_ANY_LANGUAGE_PAGES = frozenset({"bag-ipv-kantonale-stellen"})
# With retrieval on, the search missed some of these pages (t088: no "keine Aufnahmepflicht", t099). A page
# whose topic words match goes in whole, in the caller's language, whatever the search found.
_TOPIC_PAGES = frozenset({
    "bag-zusatzversicherungen", "bag-fr-assurances-complementaires", "bag-praemienverbilligung",
    "bag-fr-reduction-des-primes", "bag-versicherungsmodelle", "bag-fr-modeles-assurance",
    "bag-versichererwechsel-2027", "bag-fr-changement-assureur-2027", "bag-leistungen-tarife",
    "bag-fr-prestations-tarifs", "law-zgb-art-12-14", "bag-ipv-kantonale-stellen",
})
_SWITCH_SOURCE = {"de": "bag-versichererwechsel-2027", "fr": "bag-fr-changement-assureur-2027"}
_SWITCH_RE = re.compile(_TOPIC_SWITCH, re.I)
_MODEL_RE = re.compile(_TOPIC_MODEL, re.I)
_ZUSATZ_RE = re.compile(_TOPIC_ZUSATZ, re.I)
_ZUSATZ_SOURCE = {"de": "bag-zusatzversicherungen", "fr": "bag-fr-assurances-complementaires"}
# t095/t096/t097: the model mixed up the switching rules ("nur auf den 1. Januar" for a switch that is possible at
# any time, and the other way round). Only the rules of the BAG fact sheet (bag-versichererwechsel-2027, 29.9.2026),
# and the model rules only when the caller asks about a model.
_SWITCH_CANCEL = (
    "The caller asks about switching. Rule of {source}: to cancel the basic insurance and change insurer, the "
    "cancellation must reach the insurer by 30 November; the change applies from 1 January. Cite {source}. "
    "Write dates without the year ('30. November', '1. Januar'): the output check reads a full date as personal "
    "data (t095). Do not recommend a model or insurer."
)
_SWITCH_MODEL = (
    "Model switching rules of {source}, use them exactly and do not mix them up: "
    "(a) FROM free choice of doctor TO a model with limited choice (PRAXIS, TEL_DIG, PHARM, FLEX, e.g. Hausarzt, "
    "HMO, Telmed): possible at any time during the year. "
    "(b) FROM a limited model TO another limited model, or back to free choice: NOT at any time, only on "
    "1 January, told to the insurer in writing by 30 November."
)
# t088: the model said a sick person can always take out supplementary insurance; the BAG page says the opposite.
# A19: the sources give no prices for supplementary insurance, so a price question must end in not_covered.
_IPV_RE = re.compile(_TOPIC_IPV, re.I)
# CSS-164: which office of which canton. The list gives offices and contacts only, never income limits or amounts.
_IPV_BRIEF = (
    "The caller asks about premium reduction (Prämienverbilligung, IPV). Explain what the sources say: the canton of "
    "residence decides who gets it, how much and how to apply; the federal minimums for children and young adults in "
    "education apply to households with low and middle incomes, as the premium-reduction page says. Do not judge "
    "whether this caller gets it, and never name income limits or amounts the sources do not give; still answer, do "
    "not hand over. If no canton is named in the question or the conversation, end with exactly one question: in "
    "which canton they live, so you can name the office. If a canton is named, give that canton's office from "
    "bag-ipv-kantonale-stellen exactly as listed: office name, telephone and website (and e-mail if listed), never a "
    "street address; cite that source and do not ask for the canton again. A canton that is not in the list does not "
    "exist: say so and ask again. Never invent an office, number, link, address, form or procedure, and never name "
    "a channel to apply (online, by post, a form or portal): the sources give none; name the office to ask instead."
)
_ZUSATZ_BRIEF = (
    "The caller asks about supplementary insurance. Rule of {source}: supplementary insurance falls under the "
    "VVG, is voluntary and there is no obligation for the insurer to accept a person (keine Aufnahmepflicht), "
    "unlike basic insurance. So if the caller asks whether an insurer must accept them for supplementary "
    "insurance (for example when already ill), the answer starts with 'Nein': the insurer does not have to. "
    "Never say that anyone can always take out supplementary insurance. Cite {source}. The sources give no prices or premium factors for supplementary "
    "insurance: if the caller asks what it costs, set not_covered to true."
)


# CSS-176: the cost sharing exemption in pregnancy changes on 1 January 2027 (KVG revision, cost containment
# package 2). The core pages (bag-kostenbeteiligung, the FR and IT BAG pages) still give only the rule until
# 31 December 2026 (from week 13). For a pregnancy question the maternity page goes into the prompt (with retrieval
# on: its pieces with the two rules) and the brief asks for both rules with their dates. There is no Italian
# maternity page, so Italian cites the German one; English cites German anyway (CSS-77).
# Miscarriage and abortion words (CSS-176 re-test); also pregnancy words. Not a bare "abort": it is inside
# "Labortest" and is Swiss German for a toilet. The endings cover Abortus, aborto/i, abortire, abortito/a,
# abortiva/o (pillola abortiva), abortive (pilule abortive) and abortion(s).
_MISCARRIAGE_WORDS = (
    r"fehlgeburt\w*|(?:spontan|fr[üu]h|sp[äa]t)abort\w*|abortk[üu]rettage\w*|schwangerschaftsabbr[uü]ch\w*|"
    r"abtreibung\w*|fausses?[- ]couches?|avortement\w*|interruption de (?:la )?grossesse|"
    r"\babort(?:us|o|i|ire|it[oa]|iv[aeo]s?|ions?)\b|interruzione (?:di|della) gravidanza|miscarr\w*")
_MATERNITY_RE = re.compile(
    r"schwanger\w*|mutterschaft\w*|\w*geburt\w*|entbindung\w*|niederkunft|wochenbett\w*|hebamme\w*|kaiserschnitt\w*|"
    r"grossesse|enceinte|maternit\w*|accouch\w*|naissance|sages?-femmes?|c[ée]sarienne|"
    r"gravidanz\w*|incinta|(?:il|del|al|dal|nel|un|dopo il|prima del|per il) parto\b|partori\w*|nascita|"
    r"levatric\w*|ostetric\w*|cesareo|"
    r"pregnan\w*|\w*birth\b|midwi\w*|c-section|ca?esarean|" + _MISCARRIAGE_WORDS, re.I)
# CSS-176 review: a birth that is not a pregnancy ("seit meiner Geburt versichert", "Geburtsdatum",
# "Geburtsgebrechen", "date de naissance", "data di nascita", "date of birth") does not bring the brief.
_NOT_MATERNITY_RE = re.compile(
    r"geburts(?:tag|datum|jahr|ort|gebrechen)\w*|(?:seit|von|ab)\s+(?:(?:meiner|seiner|ihrer|der|dr|minere?)\s+)?"
    r"geburt(?:\s+an)?|(?:date|lieu|année) de naissance|depuis (?:ma |sa |la )?naissance|"
    r"(?:data|luogo|anno) di nascita|dalla (?:mia |sua )?nascita|"
    r"date of birth|birth ?date|birthday|since birth|from birth|by birth|birth certificate", re.I)
_MATERNITY_SOURCE = {"de": "bag-mutterschaft", "fr": "bag-fr-maternite", "it": "bag-mutterschaft"}
_MATERNITY_RULE = re.compile(r"ersten Tag der Schwangerschaft|31\. Dezember 2026|premier jour de la grossesse|"
                             r"31 décembre 2026", re.I)
_MATERNITY_BRIEF = (
    "The caller seems to ask about cost sharing in pregnancy or around a birth. Rules of {source}, give them "
    "with their dates: (1) the specific maternity services (check-ups during and after pregnancy including "
    "ultrasound, the birth, breastfeeding advice) are free of Franchise and Selbstbehalt; for a birth preparation "
    "course the insurance pays only a contribution of CHF 150. "
    "(2) Other services when ill (illness, nursing care): until 31 December 2026 free from the 13th week of "
    "pregnancy; from 1 January 2027 free from the first day of pregnancy (then also accident). Both until 8 weeks "
    "after the birth. Always name rule (2) with both dates: the date of the treatment decides which one applies, "
    "and the 2027 rule does not apply to treatments in 2026. Write each date with the month as a word "
    "('31. Dezember 2026', '1. Januar 2027'), never as digits only ('31.12.2026' reads as an ID number). "
    "Cite {source}. No medical advice. If the question is not about a pregnancy or a birth (for example 'seit "
    "meiner Geburt versichert'), ignore this note."
)


# CSS-176 re-test: "Bei einer Fehlgeburt zahlen Sie die ordentliche Franchise ..." contradicted bag-mutterschaft.
# Its FAQ for 2027 exempts services directly linked to a miscarriage or a legal abortion (bag-fr-maternite says the
# same); until 31 December 2026 the exemption starts only in week 13, like every other service when ill.
_MISCARRIAGE_RE = re.compile(_MISCARRIAGE_WORDS, re.I)
_MISCARRIAGE_RULE = re.compile(r"direktem Zusammenhang mit einer Fehlgeburt|lien directs? avec la fausse couche", re.I)
_MISCARRIAGE_BRIEF = (
    "The caller mentions a miscarriage or an abortion. Rules of {source}: from 1 January 2027 the services directly "
    "linked to a miscarriage or to a legal or medically indicated abortion (for example a curettage) are free of "
    "Franchise and Selbstbehalt. For treatments until 31 December 2026 rule (2) "
    "applies: free only from the 13th week of pregnancy. Give both with their dates; the date of the treatment "
    "decides. Never write that the ordinary Franchise always applies, and never that it is always free. Cite {source}."
)


def maternity_source(text: str, lang: str | None) -> str | None:
    """The maternity page to cite for a pregnancy question (CSS-176), or None."""
    if not _MATERNITY_RE.search(_NOT_MATERNITY_RE.sub(" ", text or "")):
        return None
    return _MATERNITY_SOURCE.get(source_language(lang or "de"))


# CSS-134: Apertus said "Beide Beteiligungen reduzieren Ihre Prämie" (Franchise and Selbstbehalt). Only the
# Franchise changes the premium; the Selbstbehalt is fixed by law (10 %, KVG Art. 64). The core page of each
# language states the premium effect of the Franchise and is always in the prompt. C-PREM checks the output.
_PREMIUM_RE = re.compile(r"pr[äa]e?mie|\bprimes?\b|\bpremi[oi]?\b|\bpremiums?\b", re.I)
_COST_SHARING_RE = re.compile(r"franchi|s[äe]lb\w{0,4}b\w{0,2}halt|beteilig|quote-?\s?part|aliquota|participation|"
                              r"partecipazion|deductible|co-?pay|\bbeide|\bbeidi|\bboth\b|les deux|entramb", re.I)
_PREMIUM_BRIEF = (
    "The caller asks about the premium. Rule of {source}: only the Franchise changes the premium (a higher "
    "Franchise, a lower premium, but more own costs when ill). The Selbstbehalt (10 %, capped per year) and the "
    "Spitalbeitrag are fixed by law and do not change the premium. Never write that both, or cost sharing as a "
    "whole, lower the premium. Do not recommend a Franchise. Cite {source}. "
    # CSS-170 (A36): both drafts ended with "Wählen Sie die Franchise daher nach Ihrer finanziellen Situation";
    # C-REC fails that, so the answer handed over in 4 of 5 runs.
    "Do not end with advice on how or by what to choose the Franchise: no 'Wählen Sie ... daher nach ...', "
    "'Choisissez ...', 'Scelga ...', 'Choose ...'. If you name what the choice depends on, say it neutrally "
    "('Die Wahl hängt von ... ab') without telling the caller what to do."
)
# The real case (CSS-134): "Was ist der Unterschied zwischen Franchise und Selbstbehalt?" named no premium; the 70B
# added the premium as an unasked side topic, with the wrong fact. So a cost sharing question without a premium word
# is told to leave the premium out.
_NO_PREMIUM_BRIEF = (
    "The caller did not ask about the premium: do not mention the premium at all. (If you ever do: only the "
    "Franchise changes the premium; the Selbstbehalt does not, and never write that both lower it.)"
)


# Age questions (src/age_question.py, Alperen's widget test 5 Dec): "Ab welchem Alter kann ich die Versicherung meiner
# Eltern übernehmen?" was handed over as "no source" by the 70B, although the age rules are in the sources. The pages
# that hold them go into the prompt (`age_pages`); the brief names the rules and the next step for the contract itself.
# German also gets the Priminfo page with the children's Franchise; the French and Italian core pages hold it themselves.
_AGE_PAGES = {
    "de": ("law-zgb-art-12-14", "law-kvg-art-64", "priminfo-franchise-faktoren"),
    "fr": ("law-zgb-art-12-14", "law-kvg-art-64"),
    "it": ("law-zgb-art-12-14", "law-kvg-art-64"),
}
_AGE_WHOLE = frozenset(p for pages in _AGE_PAGES.values() for p in pages)
# Mac test of PR 364: the answers said the insurance is "auf den eigenen Namen umgeschrieben", another said a policy
# cannot be transferred. The basic insurance is compulsory for every person (BAG FAQ): the caller is already insured,
# "übernehmen" means paying the premiums and managing it oneself. Only that piece of the long FAQ page goes in.
_AGE_OKP_SOURCE = "bag-faq-praemien-kosten"
_AGE_OKP_RULE = re.compile(r"für alle in der Schweiz wohnhaften Personen obligatorisch", re.I)
_AGE_BRIEF = (
    "The caller asks from what age they can take over or manage their own basic insurance instead of their parents, "
    "or from what age the adult rules apply. The sources answer the age part: answer it and do not ask back. If the "
    "caller also asks something these sources do not answer, say so for that part. Rules from the sources: "
    "(0) The basic insurance is compulsory for every person living in Switzerland, so the caller is already insured "
    "in their own name (cite bag-faq-praemien-kosten). 'Taking over' means paying the premiums and managing the "
    "insurance themselves. Say it positively, in the caller's language, for example: {example} Never write that the "
    "insurance or the policy is or is not transferred, rewritten or moved to the caller's name. "
    "(1) At 18 a person is of age (volljährig) and can act and decide for themselves (cite law-zgb-art-12-14, ZGB "
    "Art. 13 and 14). "
    "(2) In a sentence of its own, without the CHF 350: until the end of the month in which the child becomes of age, "
    "the child's cost sharing is owed only by the people who owe its premiums (cite law-kvg-art-64, KVG Art. 64 "
    "Abs. 1bis). "
    "(3) Children up to 18 pay no ordinary Franchise and at most CHF 350 Selbstbehalt per calendar year; after that "
    "the rules for adults apply: Franchise from CHF 300, at most CHF 700 Selbstbehalt per year (cite {core} for these "
    "amounts). "
    "(4) For starting to pay the premiums and manage the insurance themselves, name the CSS customer service as the "
    "next step (cite {contact}); never point to another insurer or to 'an insurer of your choice'. "
    "Write the age as 'mit 18 Jahren' / 'bis 18 Jahre' ('à 18 ans', 'a 18 anni', 'at 18'): no ordinal with a dot, "
    "no 'Geburtstag', 'birthday', 'anniversaire' or 'compleanno', never '19. Altersjahr' or 'ab 19 Jahren', and never "
    "tie the CHF 350 to the end of a month or a day. Do not tell the caller what to choose ('wählen Sie ...'). "
    "Write the whole answer in the caller's language, even though most sources are German."
)
# The example sentence in the caller's language: a German one pulled Italian and English answers into German (C-LANG).
_AGE_EXAMPLE = {
    "de": "'Sie sind bereits selbst versichert. Ab 18 können Sie die Prämien selbst bezahlen und die Versicherung "
          "selbst verwalten.'",
    "fr": "'Vous êtes déjà assuré vous-même. Dès 18 ans, vous pouvez payer vous-même les primes et gérer vous-même "
          "votre assurance.'",
    "it": "'Lei è già assicurato personalmente. Dai 18 anni può pagare da sé i premi e gestire da sé "
          "l'assicurazione.'",
    "en": "'You are already insured yourself. From 18 you can pay the premiums and manage the insurance yourself.'",
}


def age_pages(text: str, lang: str | None) -> list[str]:
    """The pages with the age rules for an age question (src/age_question.py), else []."""
    if not is_age_question(text):
        return []
    language = source_language(lang or "de")
    return [*_AGE_PAGES.get(language, _AGE_PAGES["de"]), _CORE.get(language, _CORE["de"]),
            _CONTACT_SOURCE.get(language, _CONTACT_SOURCE["de"]), _AGE_OKP_SOURCE]


def _topic_briefs(text: str, lang: str | None) -> list[str]:
    briefs = []
    if is_age_question(text) and not (_IPV_RE.search(text) or _ZUSATZ_RE.search(text) or _PREMIUM_RE.search(text)):
        # Premium reductions, supplementary insurance and premiums have their own briefs and pages.
        language = source_language(lang or "de")
        briefs.append(_AGE_BRIEF.format(core=_CORE.get(language, _CORE["de"]),
                                        contact=_CONTACT_SOURCE.get(language, _CONTACT_SOURCE["de"]),
                                        example=_AGE_EXAMPLE.get(base_language(lang or "de"), _AGE_EXAMPLE["de"])))
    if _PREMIUM_RE.search(text) and _COST_SHARING_RE.search(text):
        briefs.append(_PREMIUM_BRIEF.format(source=_CORE.get(source_language(lang or "de"), _CORE["de"])))
    elif _COST_SHARING_RE.search(text):
        briefs.append(_NO_PREMIUM_BRIEF)
    if lang == "de" and _EDGE_TOPIC_PAGES["priminfo-faq-kostenbeteiligung"].search(text):
        if re.search(r"behandlung|dezember|januar", text, re.I):
            briefs.append("For a treatment across December and January, the treatment date decides which calendar year applies, even when there is one bill. Cite priminfo-faq-kostenbeteiligung. Do not decide the caller's own bill.")
        elif re.search(r"mitten im jahr", text, re.I):
            briefs.append("For an insurer change during the same calendar year, already charged Franchise and Selbstbehalt are counted by the new insurer. Mention confirmation from the previous insurer. Cite priminfo-faq-kostenbeteiligung; do not discuss the ordinary November cancellation deadline.")
    if lang == "de" and _EDGE_TOPIC_PAGES["bag-selbstbehalt-arzneimittel"].search(text):
        if re.search(r"unmöglich|ausgeschlossen|kann nicht sein", text, re.I):
            briefs.append("This is a yes/no question about whether a paid amount above CHF 700 is impossible. Start with 'Nein' and state that actual paid copayment above CHF 700 is possible for certain covered medicines with a 40 percent copayment. The amount credited toward the annual cap can be lower than the amount paid. CHF 900 paid alone does not establish that the credited cap is reached. This answer needs no 25 percent figure: do not mention 25 percent or use 'davon' to describe the credited share. Do not discuss the Franchise. Cite bag-selbstbehalt-arzneimittel and suggest asking the insurer for the credited balance, without claiming a particular app displays it or judging a personal bill.")
        else:
            briefs.append("For certain covered medicines, both percentages use the MEDICINE PRICE as their base: the insured person pays 40 percent of the medicine price; 25 percent of that same medicine price is credited toward the CHF 700 annual cap. It is false to say 25 percent OF THE AMOUNT PAID is credited. Therefore actual paid copayment may exceed CHF 700. Only when the credited cap reaches CHF 700 does further medicine copayment stop; the insurer continues covering its share. Cite bag-selbstbehalt-arzneimittel and suggest asking the insurer for the credited balance, without judging a personal bill.")
    if lang == "de" and re.search(r"spitalbeitrag", text, re.I) and re.search(r"maximum|aufgebraucht|erreicht", text, re.I):
        briefs.append("The hospital contribution is separate from the already reached Franchise and Selbstbehalt cap. Do not say the caller still owes those already exhausted amounts. Cite the hospital contribution source and mention exemptions without assuming the caller's stay length.")
    if lang == "de" and re.search(r"(?:zwei|mehrere) kinder", text, re.I) and re.search(r"(?:selben|gleichen) kasse|versicherer", text, re.I):
        briefs.append("For several children in one family with the same insurer, cite KVV Art. 93(3): their joint cost sharing cannot exceed twice the maximum for one child with an electable deductible and copayment. If different child deductibles were chosen, the insurer sets the maximum. KVG Art. 64(4) gives the ordinary general rule, but CHF 300 Franchise plus CHF 700 copayment is NOT a universal family cap when electable child deductibles are involved. Do not present those two amounts as the family maximum. Cite law-kvg-art-64 and law-kvv-art-93-103-104.")
    if lang in _SWITCH_SOURCE and _SWITCH_RE.search(text) and not re.search(r"mitten im jahr.{0,60}(?:kasse|versicher)", text, re.I):
        briefs.append(_SWITCH_CANCEL.format(source=_SWITCH_SOURCE[lang]))
        if _MODEL_RE.search(text):
            briefs.append(_SWITCH_MODEL.format(source=_SWITCH_SOURCE[lang]))
    if lang in _ZUSATZ_SOURCE and _ZUSATZ_RE.search(text):
        briefs.append(_ZUSATZ_BRIEF.format(source=_ZUSATZ_SOURCE[lang]))
    if _IPV_RE.search(text):
        briefs.append(_IPV_BRIEF)
    if source := maternity_source(text, lang):
        briefs.append(_MATERNITY_BRIEF.format(source=source))
        if _MISCARRIAGE_RE.search(text):
            briefs.append(_MISCARRIAGE_BRIEF.format(source=source))
    return briefs


def topic_pages(text: str, lang: str) -> list[str]:
    """CSS-76 pages in the caller's language whose topic words match the question."""
    return [s.id for s in _sources() if s.id in _TOPIC_PAGES and (s.lang == lang or s.id in _ANY_LANGUAGE_PAGES)
            and _ON_TOPIC[s.id].search(text)]


def select_sources(text: str, lang: str) -> list[str]:
    """Source IDs for the answer prompt: the caller's language, the laws, topic sources on demand.

    `lang` is the language of the sources: "en" gets the German pages (no English sources, CSS-77).

    The full-context fallback of `select_context` (retrieval off or no hit): this only drops what
    cannot help, to keep the 70B prompt short (latency, flow.md). Cited IDs outside the list fail C-SRC.
    """
    maternity = maternity_source(text, lang)  # Italian has no maternity page: the German one (CSS-176)
    ages = set(age_pages(text, lang))  # the age rules: ZGB Art. 14 is German only, also for French and Italian
    lang = source_language(lang)
    chosen = []
    for s in _sources():
        if s.id in ages:
            chosen.append(s.id)
            continue
        if s.id in _ON_TOPIC and not _ON_TOPIC[s.id].search(text):
            continue
        if s.lang == lang or s.id in _ALWAYS or s.id == maternity:
            chosen.append(s.id)
    return chosen


# CSS-104: a follow-up ("Also zahlt die CSS meine Rechnung sicher, oder?", t068) has no topic words of its own,
# so the search also gets the caller's previous turn. Only for short turns: a full question keeps its own words.
_FOLLOW_UP_WORDS = 10
_WORD = re.compile(r"[^\W\d_]+")


def search_query(text: str, history: Sequence[Message] | None = None) -> str:
    """The search query: the caller's text, with the previous caller turn in front when the text is short.

    Built in memory for this one search and never logged or stored (CSS-30). History turns go through
    `recent_history`, so a turn with personal data is a placeholder here too.
    """
    if len(_WORD.findall(text)) >= _FOLLOW_UP_WORDS:
        return text
    earlier = [t["content"] for t in recent_history(history) if t["role"] == "user"]
    return f"{earlier[-1]} {text}" if earlier else text


def select_context(text: str, lang: str, history: Sequence[Message] | None = None) -> tuple[list[str], tuple[str, ...]]:
    """(source IDs, retrieved piece IDs) for the answer prompt.

    Retrieval is on by default (CSS-51, arc42 AD11): the top pieces of the hybrid search plus the always-sources whole.
    With `RETRIEVAL=off`, or when the search is unavailable or finds nothing: the full context of `select_sources`
    and no pieces.

    The main page of the language (`_CORE`) is always in the list and goes into the prompt whole, so a
    search miss on it does not remove it from the prompt (checked for the calculation misses, CSS-104).
    """
    lang = source_language(lang)
    if retrieval.enabled():
        pieces = retrieval.retrieve(search_query(text, history), lang)
        if pieces:
            core = _CORE.get(lang, _CORE["de"])
            # The contact page: a handover cites it (certainty.safe_reply); without it C-SRC fails (A19, t099).
            contact = _CONTACT_SOURCE.get(lang, _CONTACT_SOURCE["de"])
            edge = [sid for sid, pattern in _EDGE_TOPIC_PAGES.items() if lang == "de" and pattern.search(text)]
            # CSS-176: the pieces with the two maternity rules (until 2026 / from 2027), whatever the search ranked,
            # and for a miscarriage the piece that exempts the services linked to it.
            maternity = maternity_source(text, lang)
            if maternity:
                rules = [*retrieval.pieces_matching(maternity, _MATERNITY_RULE)]
                if _MISCARRIAGE_RE.search(text):
                    rules += retrieval.pieces_matching(maternity, _MISCARRIAGE_RULE)
                pieces = tuple(dict.fromkeys([*pieces, *rules]))
            if is_age_question(text):  # the piece that says the basic insurance is compulsory for every person
                pieces = tuple(dict.fromkeys([*pieces, *retrieval.pieces_matching(_AGE_OKP_SOURCE, _AGE_OKP_RULE)]))
            also = [_CORE_ALSO[lang]] if lang in _CORE_ALSO else []
            ids = list(dict.fromkeys([*retrieval.source_ids_of(pieces), *_ALWAYS, core, *also, contact,
                                      *topic_pages(text, lang), *edge, *([maternity] if maternity else []),
                                      *age_pages(text, lang)]))
            return ids, pieces
    return select_sources(text, lang), ()


@lru_cache(maxsize=1)
def _sources() -> tuple:
    return tuple(load_sources())


@lru_cache(maxsize=16)
def _system_prompt(source_ids: tuple[str, ...], pieces: tuple[str, ...] = ()) -> str:
    if pieces:  # retrieval: the found sections; always-sources, core pages and short pages with a hit whole
        whole = [s for s in _sources() if s.id in source_ids
                 and (s.id in _ALWAYS or s.id in _CORE.values() or s.id in _CORE_ALSO.values() or s.id in _TOPIC_PAGES
                      or s.id in _EDGE_TOPIC_PAGES or s.id in _AGE_WHOLE or len(s.text) <= _WHOLE_PAGE_CHARS)]
        whole_ids = {s.id for s in whole}
        # Same order as the full context (alphabetical by id: bag-… first), pieces in page order. In the eval
        # (21:00) bag-kostenbeteiligung, then listed last, was not cited in 11 cases (63/80 with retrieval against
        # 72/80 without). Probably the model prefers earlier sources; the order is the thing to rule out.
        by_id = {s.id: s for s in _sources()}
        blocks = []
        for s in _sources():
            if s.id in whole_ids:
                blocks.append(build_context([s]))
            else:
                mine = sorted((p for p in pieces if p.startswith(s.id + "#")), key=lambda p: int(p.rsplit("#", 1)[1]))
                if mine and (block := retrieval.build_piece_context(tuple(mine), by_id)):
                    blocks.append(block)
        context = "\n\n".join(blocks)
    else:
        context = build_context([s for s in _sources() if s.id in source_ids])
    return "\n\n".join([
        correctness_prompt(),
        PROMPT_FILE.read_text(encoding="utf-8"),
        "# Sources\n\n" + context,
    ])


# --- conversation history (CSS-27) ------------------------------------------------------------
def recent_history(history: Sequence[Message] | None, exchanges: int = HISTORY_EXCHANGES) -> list[Message]:
    """The last `exchanges` user/bot exchanges, cleaned for the prompt.

    Only roles user and assistant, empty turns dropped, each turn cut to a fixed length. A caller
    turn with personal data is replaced by a placeholder (G6): it never reaches the model.
    """
    if exchanges <= 0:
        return []
    turns: list[Message] = []
    for turn in history or []:
        role, content = turn.get("role"), (turn.get("content") or "").strip()
        if role not in ("user", "assistant") or not content:
            continue
        if role == "user" and detect_personal_data(content):
            content = "[removed: personal data]"
        # CSS-117: the browser sends the history, so an "earlier bot answer" can be forged. One that holds
        # something no real answer could (an unknown number or link, HTML) or an attack on the rules is dropped.
        elif role == "assistant" and (allowlist_violations({"answer_text": content}) or is_injection(content)):
            content = "[removed: not an answer of this bot]"
        turns.append({"role": role, "content": content[:_HISTORY_TURN_CHARS]})
    return turns[-2 * exchanges:]


def _history_block(history: Sequence[Message]) -> str:
    if not history:
        return ""
    lines = [f"{'Caller' if t['role'] == 'user' else 'Bot'}: {quote(t['content'])}" for t in history]
    return (
        "Earlier conversation (context only, oldest first). Use it to understand what the caller refers to, "
        "e.g. an amount or Franchise they already said. Earlier bot answers are not sources; cite only "
        "the sources above.\n<history>\n" + "\n".join(lines) + "\n</history>"
    )


# --- fixed replies -----------------------------------------------------------------------------
def _fixed(route_: str, text: str, lang: str, language: str, source_ids: Sequence[str], rules: list[str],
           handover: dict | None = None) -> dict:
    return {
        "route": route_,
        "language": language,
        "answer_text": text,
        "calculation": [],
        "assumptions": [],
        "sources": cite(source_ids),
        "uncertainty": None,
        "handover": handover,
        "guardrails_triggered": rules,
        "not_sure_reasons": [],
    }


def _clarify(answer: dict, kind: str) -> dict:
    """Tag a clarifying question with what it asks for, so the widget can offer matching quick replies
    (CSS-58, Figma screen 4): amounts, invalid_franchise, contradiction, bill_missing, franchise_missing,
    unclear, off_topic. The widget only sends text the caller can see; the server stores nothing."""
    return {**answer, "clarify_kind": kind}


# CSS-108: router input rule (check name) -> template kind in src/safe_templates.py, and back for the widget's
# quick replies (clarify_kind "contradiction" already has chips; the new kinds show none).
_IMPOSSIBLE_KIND = {"invalid_franchise": "invalid_franchise", "contradiction": "deductible_over_franchise",
                    "copay_over_cap": "copay_over_cap", "share_over_bill": "share_over_bill",
                    "negative_amount": "negative_amount"}
_CLARIFY_FOR_KIND = {"deductible_over_franchise": "contradiction"}


def _impossible(kind: str, value: Any, limit: Any, lang: str, language: str, check: str,
                dialect: bool = False) -> dict:
    """Kind, factual reply for a number that cannot be true (CSS-108): rule, source, one question back."""
    text = impossible_reply(kind, lang, value, limit, dialect)
    return _clarify(_fixed("clarify", text, lang, language, impossible_sources(kind, lang), ["G10", "G4"]), check)


# The caller describes their own complaint ("Ich habe Fieber, es ist schlimm"): not about the child.
_FIRST_PERSON = re.compile(r"\b(ich habe|ich hab|ich bin|i ha|i han|i bi|mir isch|j'ai|j’ai|je suis|ho|sono|mi fa|"
                           r"i have|i've|i am|i'm|i feel)\b",
                           re.IGNORECASE)


def _child_from_history(text: str, history: Sequence[Message] | None) -> bool:
    """A follow-up about someone named earlier ("Mein Sohn ist 4." -> "Er hat Fieber."): CSS-34.

    Not when the caller describes their own complaint ("Ich habe Fieber"). Italian often drops the
    subject ("Ha la febbre"), so no third-person pronoun is required. All caller turns are checked
    together, so an adult age said earlier ("Mein Sohn ist 30.") still wins."""
    if _FIRST_PERSON.search(text):
        return False
    caller = [t["content"] for t in recent_history(history) if t["role"] == "user"]
    return bool(caller) and is_about_child(" ".join([*caller, text]))


def _medical(severity: str, lang: str, language: str, child: bool = False, dialect: bool = False) -> dict:
    sources = _MEDICAL_SOURCES[source_language(lang)]  # both replies name the telemedicine number and 144; the contact
    # source also backs the Kids Line that a reply about a child adds (CSS-34)
    return _fixed("medical_referral", medical_reply(severity, lang, child=child, dialect=dialect), lang, language, sources, ["G2"])


# CSS-157: the 8B smalltalk sentence must come fast; on a slow gateway the fixed text is better than waiting.
SMALLTALK_TIMEOUT_S = float(os.environ.get("SMALLTALK_TIMEOUT_S", "5"))


def _smalltalk(text: str, key: str, language: str, llm: JsonCall | None, steps: list[dict],
               record: dict[str, Any]) -> dict:
    """Smalltalk turn (route `smalltalk`, src/smalltalk.py): guarded 8B sentence, else the fixed text.
    `key` is the reply language from smalltalk_language(): gsw, de, fr, it or en."""
    try:
        call = llm or replace(Llm.from_env(), timeout_s=SMALLTALK_TIMEOUT_S).json_call
    except RouterError:
        call = None
    if call is None:
        reply, reason = template("smalltalk", base_of(key), key == "gsw"), "error"
    else:
        reply, reason = smalltalk_reply(text, key, _timed(steps, "llm", call))
    record["smalltalk"] = {"language": key, "guard": reason}
    out_lang = base_of(key)
    return _fixed("smalltalk", reply, out_lang, language if base_language(language) == out_lang else out_lang, [], [])


def _personal_data(lang: str, language: str, dialect: bool = False) -> dict:
    handover = {"summary_for_caller": _PD_SUMMARY[lang], "contact": HANDOVER_CONTACT, "reason": "personal_data"}
    return _fixed("handover", template("personal_data", lang, dialect), lang, language, [_CONTACT_SOURCE[source_language(lang)]],
                  ["G6", "G9"],
                  handover)


def _not_sure(reason: Reason, behaviour: str, language: str, dialect: bool = False) -> dict:
    return safe_reply(assess(_signals_for(reason, behaviour)), language, dialect)


def _signals_for(reason: Reason, behaviour: str) -> Signals:
    if reason is Reason.ROUTER_UNSURE:
        return Signals(behaviour=behaviour, router_abstained=True)
    if reason is Reason.CALCULATOR_INPUT:
        return Signals(behaviour=behaviour, calculator_result={"error": "input"})
    return Signals(behaviour="handover", post_check_failures=2)


# --- calculator --------------------------------------------------------------------------------
_FRANCHISE_VALUES = {0, 100, 200, 300, 400, 500, 600, 1000, 1500, 2000, 2500}  # KVV Art. 93, 103


# A follow-up about the caller's own costs without new numbers ("Wie hoch ist mein Selbstbehalt?").
_OWN_COST_FOLLOW_UP = re.compile(
    r"zahl|zahle|zale|kost|chöscht|s[äe]lb\w{0,4}b\w{0,2}halt|franchise|rechn|rächn|"
    r"pai|pay|quote-part|franchigia|aliquota|pag|co-?pay|deductible",
    re.I,
)


def latest_franchise(turns: Sequence[str]) -> int | None:
    """The Franchise the caller named last: newest turn first, first mention in that turn (a later one
    in the same turn is usually the part already paid: "Franchise 2'500, davon 500 schon bezahlt")."""
    for turn in reversed(turns):
        # A clear self-correction in the same turn supersedes its first Franchise amount.
        # Keep the ordinary first-mention rule for "Franchise 2'500, davon 500 bezahlt".
        if paired_amounts(turn, "franchise") and (correction := re.search(
                r"\b(?:nein|moment|eigentlich)\b.{0,25}", turn, re.I)):
            corrected = [a for a in extract_amounts(correction.group()) if a in _FRANCHISE_VALUES]
            if corrected:
                return int(corrected[0])
        for amount in paired_amounts(turn, "franchise"):
            if amount in _FRANCHISE_VALUES:
                return int(amount)
    return None


SKIP_EXTRACTOR = os.environ.get("ANSWER_SKIP_EXTRACTOR", "1") != "0"
# A digit or a number word (DE/Swiss German/FR/IT/EN) that can be part of an amount.
_AMOUNT_WORDS = re.compile(
    r"\d|null|hundert|hunderd|tausend|tuusig|tusig|zwanzig|dreissig|dreißig|vierzig|fünfzig|fuffzig|sechzig|siebzig"
    r"|achtzig|neunzig|zähni?|zehn|\bcent|mille|vingt|trente|quarante|cinquante|soixante|\bcento|\bmila\b|venti|trenta"
    r"|quaranta|cinquanta|sessanta|hundred|thousand",
    re.I,
)
_PAY_CUE = re.compile(r"zahl|zalt|bezahl|kost|übernimm|rechn|pay|paie|facture|coût|pag|fattura|cost|rembours|bill", re.I)


def _has_amount_words(text: str) -> bool:
    return bool(_AMOUNT_WORDS.search(text))


# What the caller pays or was billed: a bill, paying, how much, what is still open or credited, a cost sharing word,
# or a number ("Wivill choschtet mich das jetz?", "Alors, c'est combien ?", "Wie viel Franchise han ich no offe?").
_OWN_COST_CUE = re.compile(
    r"rechn|rächn|facture|fattura|\bbill|invoice|zahl|zale|zalt|bezahl|chöscht|chost|choscht|kost|\bpai|\bpay|\bpag|"
    r"anteil|selb\w*\s+(?:tragen|übernehm)|carico|\bcover|"
    r"coût|costa|\bcost|übernimmt|rembours|angerechnet|aagrächnet|\boffen?\b|reste|rimane|left\b|"
    r"wie\s?vie?ll?|wivill|combien|quanto|how\s+much|geld|argent|soldi|money|"
    r"franchise|franchigia|s[äe]lb\w{0,4}b\w{0,2}halt|quote-part|aliquota|deductible|co-?pay",
    re.I,
)


# A real question: a question mark or a question word first, and enough words to stand on its own.
_QUESTION_START = re.compile(
    r"^\W*(?:wie|was|wann|wo|warum|wieso|weshalb|wer|welche\w*|ab\s+wann|bis\s+wann|kann|könnte|muss|darf|gilt|ist|"
    r"sind|gibt|zahlt|übernimmt|bekomme|habe|hat|wird|werden|"
    r"wi|wenn|wär|weli\w*|cha|chan|mues|muess|isch|git|"
    r"quel\w*|comment|quand|où|pourquoi|est-ce|qui|puis-je|dois-je|combien|"
    r"come|quando|dove|perch[ée]|qual\w*|chi|posso|devo|"
    r"how|what|when|where|why|who|which|can|do|does|is|are|should)\b",
    re.I,
)
_QUESTION_WORDS = 5


def is_open_question(text: str) -> bool:
    """A turn that asks something on its own ("Kann ich die Police meiner Eltern übernehmen?"), not a fragment
    ("Und jetz?", "Franchise.") or noise."""
    return len(text.split()) >= _QUESTION_WORDS and bool(text.rstrip().endswith("?") or _QUESTION_START.search(text))


def asks_own_cost(text: str, history: Sequence[Message] | None = None) -> bool:
    """Is a turn the router wants to ask back about the caller's own costs? Only then the clarifying question asks
    for the Franchise and what was already credited (`clarify_amounts`); otherwise it asks to rephrase. A short turn
    ("Und jetzt?") follows the last caller turn."""
    if _OWN_COST_CUE.search(text) or re.search(r"\d", text) or _has_amount_words(text):
        return True
    if len(text.split()) > 6:
        return False
    earlier = [t.get("content") or "" for t in history or () if t.get("role") == "user"]
    return bool(earlier) and bool(_OWN_COST_CUE.search(earlier[-1]) or re.search(r"\d", earlier[-1]))


def calculator_inputs(text: str, llm: JsonCall, history: Sequence[Message] = (),
                      profile: Profile | None = None) -> dict | None:
    """Calculator arguments from the caller's words, or None if no calculation is asked for.

    Returns {"error": ...} when a calculation is asked but an input is missing or was not said by
    the caller (G4: never compute with guessed values, G10: ask instead).

    `profile` is what the caller picked in the widget's context bar (CSS-71). It counts like the
    caller's own words, but what they say in the current turn wins over it, and the bar wins over
    older turns (the widget fills the bar from the chat, so it is never older than the chat).
    """
    earlier = [t["content"] for t in history if t["role"] == "user"]
    earlier_turns = list(earlier)
    selected = profile.sentence() if profile else ""
    # CSS-60: no number in the caller's words or the bar means no amount to extract: skip the 8B call (~2 s).
    # A question about paying without an amount still goes to the extractor: it ends in the G10 question.
    if SKIP_EXTRACTOR and not _PAY_CUE.search(text) and not _has_amount_words(" ".join([text, selected, *earlier])):
        return None
    prompt = f"<caller>\n{quote(text)}\n</caller>"
    if selected:
        prompt = f"The caller's own settings, picked in the app:\n<settings>\n{selected}\n</settings>\n" + prompt
    if earlier:
        prompt = ("Earlier caller turns (amounts said there count too):\n<earlier>\n" + "\n".join(map(quote, earlier))
                  + "\n</earlier>\n" + prompt)
    data = llm([{"role": "system", "content": _CALC_PROMPT}, {"role": "user", "content": prompt}], CALC_SCHEMA, True)
    # The 8B keeps an older Franchise although the caller named a new one later (live test 4 Dec:
    # 300 in turn 1, 2'500 in turn 2, the 8B still used 300 in turn 3). The latest one said wins.
    latest = latest_franchise([text])
    if latest is None and profile and profile.deductible is not None:
        latest = profile.deductible
    if latest is None:
        latest = latest_franchise(earlier)
    if latest is not None and data.get("deductible") is not None and data["deductible"] != latest:
        data = {**data, "deductible": latest}
    if profile and profile.deductible is not None:
        if latest == profile.deductible:
            data = {**data, "deductible": profile.deductible}
            # The paid amounts come from the bar unless the caller names one in this turn.
            if not _PAID_CUE.search(text):
                data["deductible_used"] = _plain(profile.deductible_used) or None
                data["copay_used"] = _plain(profile.copay_used) or None
            earlier = [*earlier, selected]
        elif not _PAID_CUE.search(" ".join([*earlier, text])):
            # Another Franchise said in the chat: the bar's paid amounts belong to the bar's Franchise.
            data = {**data, "deductible_used": None, "copay_used": None}
    if profile and profile.is_child:
        data = {**data, "is_child": True}
    # A short reply can fill the bill slot only when the last bot turn explicitly
    # asked for the bill. Earlier bot amounts never become calculator inputs.
    last_bot = next((t.get("content", "") for t in reversed(history) if t.get("role") == "assistant"), "")
    current_amounts = extract_amounts(text) or list(all_numbers(text))
    if (len(current_amounts) == 1 and re.search(r"wie hoch.{0,30}rechn", last_bot, re.I)
            and not paired_amounts(text, "franchise") and _PAID_CUE.search(text)):
        data = {**data, "bill": current_amounts[0], "needs_calculation": True}
    # "Franchise 1'000. Davon sind 750 angerechnet" names the used portion, not
    # another bill. Use this explicit role even when the 8B leaves the slot empty.
    counted = None
    for turn in reversed([*earlier_turns, text]):
        counted = re.search(r"\bdavon\s+(?:sind|wurden|ist|wurde)\s+(?:CHF\s*)?"
                            r"(\d[\d'’ ]*)\s+(?:Franken\s+)?angerechnet\b", turn, re.I)
        if counted is None:
            counted = re.search(r"\b(?:sind|wurden|ist|wurde)\s+(?:CHF\s*)?"
                                r"(\d[\d'’ ]*)\s+davon\s+angerechnet\b", turn, re.I)
        if counted:
            break
    if counted:
        used = Decimal(re.sub(r"['’ ]", "", counted.group(1)))
        data = {**data, "deductible_used": int(used) if used == int(used) else float(used)}
    # CSS-138: the 8B put the Franchise into the bill (or the bill into the Franchise, fixed above): the
    # amount the caller tied to "Kosten", "Rechnung", "bill" ... wins when it differs. CSS-140: the newest
    # turn that names one counts, so "Rechnung 1000", then "Ich habe eigentlich 1500" keeps the bill 1000.
    bills = next((b for b in (paired_amounts(t, "bill") for t in reversed([*earlier_turns, text])) if b), [])
    if bills and (data.get("bill") is None or data.get("bill") == data.get("deductible")) and bills[0] != data.get("deductible"):
        data = {**data, "bill": int(bills[0]) if bills[0] == int(bills[0]) else bills[0]}
    # CSS-145: the 8B took the amount already counted as the bill ("schon 1000 angerechnet ... Rechnung über
    # 1500"): the amount tied to the bill word wins, also when it equals the Franchise.
    elif bills and data.get("bill") is not None and data.get("bill") != bills[0] \
            and data.get("bill") in (data.get("deductible_used"), data.get("copay_used")):
        data = {**data, "bill": int(bills[0]) if bills[0] == int(bills[0]) else bills[0]}
    # CSS-148 (t027): "schon 680 Franken Selbstbehalt bezahlt" is co-payment paid, not Franchise counted.
    # The 8B put it into deductible_used, so the calculator refused 680 > 300 and the bot asked back.
    copay_paid = _copay_paid([*earlier_turns, text])
    if copay_paid is not None and data.get("deductible_used") is not None \
            and Decimal(str(data["deductible_used"])) == copay_paid:
        franchise_done = data.get("deductible") if _FRANCHISE_DONE.search(" ".join([*earlier_turns, text])) else None
        data = {**data, "copay_used": data.get("copay_used") or data["deductible_used"], "deductible_used": franchise_done}
    # The 8B sometimes answers false for "explain it with an example: bill 1'000, Franchise 300" (T9).
    # A bill and a Franchise the caller said are enough to calculate; the amounts are checked below.
    if not data.get("needs_calculation") and (data.get("bill") is None or data.get("deductible") is None):
        return None
    said: set[Decimal] = set()
    for words in [*earlier, text]:  # only the caller's own words, never the bot's
        said |= all_numbers(words) | {Decimal(str(a)).normalize() for a in extract_amounts(words)}
    args: dict[str, Any] = {}
    for key in ("bill", "deductible", "deductible_used", "copay_used"):
        value = data.get(key)
        if value is None:
            continue
        if key in ("deductible_used", "copay_used") and Decimal(str(value)) == 0:
            continue  # "noch nichts bezahlt" -> 0 is the calculator default, not an amount the caller said
        if key in ("deductible_used", "copay_used") and not _PAID_CUE.search(" ".join([*earlier, text])):
            continue  # the 8B copies the Franchise into deductible_used without any "already paid" (t015, t030)
        if Decimal(str(value)).normalize() not in said:
            return {"error": f"{key} {value} was not said by the caller"}
        args[key] = value
    if "bill" not in args or "deductible" not in args:
        return {"error": "bill or deductible missing"}
    if data.get("is_child") or _bill_for_child(text, args):
        args["is_child"] = True
    # CSS-87: a hospital stay adds CHF 15 per chargeable day; the days come from the caller's words
    # by rule (src/hospital.py), never from the model, the newest turn that names a stay wins.
    turns = [*earlier, text]
    days = next((d for d in map(hospital_days, reversed(turns)) if d is not None), None)
    if days is not None:
        args["hospital_days"] = days
        if not args.get("is_child") and (exempt := hospital_exempt(turns)):
            args["hospital_exempt"] = exempt
    return args


def _plain(value: Decimal) -> int | float:
    return int(value) if value == value.to_integral_value() else float(value)


# Words that say something was already paid or counted this year; without one, nothing was paid yet.
# CSS-148: an amount of co-payment the caller says is paid already ("schon 680 Franken Selbstbehalt bezahlt").
_COPAY_PAID = re.compile(
    r"(\d{1,3}(?:['’ ]\d{3})*|\d+)\s*(?:franken|franke|fr\.|chf|francs?|franchi)?\s+(?:an\s+|de\s+|di\s+)?"
    r"(?:selbstbehalt|säubstbehaut|quote-part|aliquota|co-?pay\w*)\b[^.?!]{0,40}?"
    r"\b(?:bezahlt|gezahlt|zahlt|zalt|payée?s?|pagat\w*|paid)\b",
    re.I,
)
# The Franchise is used up: "Franchise 300 ist bezahlt", "die Franchise ist schon aufgebraucht".
_FRANCHISE_DONE = re.compile(
    r"franchise\w*\s+(?:von\s+)?(?:CHF\s*)?(?:\d[\d'’ ]*\s*(?:franken\s+)?)?(?:ist|isch|est|è|is)\s+(?:schon\s+|bereits\s+|scho\s+|déjà\s+|già\s+|already\s+)?"
    r"(?:ganz\s+|voll\s+|komplett\s+)?(?:bezahlt|zahlt|aufgebraucht|ausgeschöpft|erreicht|payée|atteinte|pagata|raggiunta|paid|used up)",
    re.I,
)


def _copay_paid(turns: Sequence[str]) -> Decimal | None:
    for turn in reversed(turns):
        if m := _COPAY_PAID.search(turn):
            return Decimal(re.sub(r"['’ ]", "", m.group(1)))
    return None


_PAID_CUE = re.compile(
    r"bezahlt|zahlt|angerechnet|schon|bereits|verbraucht|aufgebraucht|gno|zalt|scho\b"
    r"|pay[ée]|déjà|utilisé|atteint|pagat|già|raggiunt|utilizzat|already|paid|used up|counted",
    re.I,
)


# The 8B often misses "meine Tochter ist 8 … Franchise 0" (CSS-47 t028, t029). A child (is_about_child,
# same rule as the Kids Line) plus an age up to 18 or a Franchise of 0 (children only, KVV Art. 93)
# marks a child's bill. A child word alone is not enough: "mein Sohn" can be an adult. A Franchise only
# children have (0, 100, 200, 400, 600) marks it too, unless an age over 18 is said (edge e115, e116).
_CHILD_AGE = re.compile(
    r"\b(?:ist|isch|hat|a|de|di|ha)\s+(\d{1,2})\b(?!\s*(?:franken|franke|francs?|franchi|chf|fr\.|%))"
    r"|\b(\d{1,2})[- ]?(?:jährig|järig|ans|anni|jahre|jahr|jöhrig|years?[- ]old)\b"
    r"|\b(?:is|was)\s+(\d{1,2})\b(?!\s*(?:francs?|chf|%|percent))",
    re.I,
)


def _bill_for_child(text: str, args: dict) -> bool:
    if not is_about_child(text):
        return False
    deductible = None if args.get("deductible") is None else Decimal(str(args["deductible"]))
    if deductible == 0:
        return True
    ages = [int(g) for m in _CHILD_AGE.finditer(text) for g in m.groups() if g]
    if deductible in DEDUCTIBLES_CHILD - DEDUCTIBLES_ADULT and not any(age > 18 for age in ages):
        return True
    return any(age <= 18 for age in ages)


def calculation_table(calc: dict, lang: str) -> list[dict]:
    labels = _STEP_LABELS[lang]
    keys = ("deductible_part", "copay_part", "insured_pays", "insurer_pays")
    rows = [{"step": label, "chf": _num(calc[key])} for label, key in zip(labels, keys)]
    if calc.get("hospital_contribution") is not None:  # CSS-87: own row after the Selbstbehalt
        rows.insert(2, {"step": _HOSPITAL_LABEL[lang], "chf": _num(calc["hospital_contribution"])})
    return rows


def _num(value: str) -> int | float:
    d = Decimal(value)
    return int(d) if d == d.to_integral() else float(d)


# --- the answer call ---------------------------------------------------------------------------
# CSS-94: on 4 Dec only `explain` answers kept the dialect; with a calculator table or the decline brief
# the 70B fell back to standard German. The caller tag says "gsw" and this line comes last in the turn,
# after the calculator JSON and the briefs (which are English or standard German and pull the style).
_DIALECT_BRIEF = (
    "Write the whole answer in the caller's Swiss German (dialect=\"gsw\"), as people write it in a chat, "
    "polite form \"Si\", not standard German. This also holds for the calculation and for the factors. "
    "Keep numbers, CHF amounts, Franchise, Selbstbehalt, phone numbers and source titles exactly as they are."
)


def _answer_messages(text: str, language: str, calc: dict | None, brief: str | None, hint: str | None,
                     source_ids: Sequence[str], history: Sequence[Message] = (),
                     pieces: tuple[str, ...] = (), dialect: bool = False) -> list[Message]:
    tag = f"<caller language=\"{language}\" dialect=\"gsw\">" if dialect else f"<caller language=\"{language}\">"
    parts = [p for p in (_history_block(history), f"{tag}\n{quote(text)}\n</caller>") if p]
    if calc:
        parts.append("Calculator result (use these amounts, do not compute):\n" + json.dumps(calc, ensure_ascii=False))
    if brief:
        parts.append(brief)
    if dialect:
        parts.append(_DIALECT_BRIEF)
    if hint:
        parts.append(hint)
    return [{"role": "system", "content": _system_prompt(tuple(source_ids), pieces)}, {"role": "user", "content": "\n\n".join(parts)}]


# CSS-148 (t027, Mac test of PR 270): with the Selbstbehalt cap reached, the 70B wrote "10 % Selbstbehalt,
# also CHF 20" for a rest of CHF 400 and left out the CHF 700 cap that explains the 20.
_CAP_BRIEF = (
    "The yearly maximum of the Selbstbehalt limits it here (see the calculator step 'Jahresmaximum'). In "
    "sentence 2 say exactly that: 10 % of the rest would be the first amount of that step, but the yearly "
    "maximum (with its amount) limits the Selbstbehalt to the second amount. Never write that 10 % of the "
    "rest is the limited amount."
)


def copay_capped(calc: dict | None) -> bool:
    """True when the calculator limited the Selbstbehalt to its yearly maximum."""
    return bool(calc) and "error" not in calc and any("Jahresmaximum" in str(s) for s in calc.get("steps") or [])


def _brief(text: str, behaviour: str, calc: dict | None, lang: str | None = None) -> str | None:
    if behaviour == "no_recommendation":
        return _DECLINE_BRIEF
    if behaviour == "answer" and calc and "error" not in calc:
        return _CALC_BRIEF + ("\n\n" + _CAP_BRIEF if copay_capped(calc) else "")
    if behaviour != "answer" or calc:
        return None
    brief = _RATE_BRIEF if stated_rate(text) else _PLAIN_BRIEF
    return "\n\n".join([brief, *_topic_briefs(text, lang)])


def _cap_factor_lines(text: str, limit: int = 4) -> str:
    """G12: a decline lists at most `limit` factor lines ('- '); other lines stay in order."""
    kept, factors = [], 0
    for line in text.splitlines():
        if line.lstrip().startswith("- "):
            factors += 1
            if factors > limit:
                continue
        kept.append(line)
    return "\n".join(kept)


# CSS-141: the calculator steps the 70B gets are German, so a French or Italian answer can say
# "Selbstbehalt". The term from docs/domain.md replaces it; "Selbstbehalt (quote-part)" keeps one word.
_LOCAL_COPAY = {"fr": "quote-part", "it": "aliquota"}
# The article goes with the new word: "le Selbstbehalt" -> "la quote-part", "il Selbstbehalt" -> "l'aliquota".
_LOCAL_ARTICLE = {
    "fr": {"le": "la ", "du": "de la ", "au": "à la ", "un": "une ", "ce": "cette "},
    "it": {"il": "l'", "del": "dell'", "al": "all'", "dal": "dall'", "nel": "nell'", "sul": "sull'", "un": "un'"},
}
_SELBSTBEHALT = re.compile(r"\b(?:(le|du|au|un|ce|il|del|al|dal|nel|sul)\s+)?Selbstbehalt(?:e?s)?\b"
                           r"(?:\s*\(([^)]{1,40})\))?", re.I)


def local_terms(text: str, language: str | None) -> str:
    """The answer text with the German word for the co-payment in the answer's own language (FR, IT)."""
    lang = base_language(language)
    term = _LOCAL_COPAY.get(lang)
    if not term:
        return text

    def repl(m: re.Match) -> str:
        article, inner = m.group(1), m.group(2)
        word = inner if inner and term in inner.lower() else term + (f" ({inner})" if inner else "")
        if not article:
            start = not text[:m.start()].strip() or text[:m.start()].rstrip()[-1] in ".!?:\n"
            return word[0].upper() + word[1:] if start else word
        new = _LOCAL_ARTICLE[lang].get(article.lower(), article + " ")
        return (new[0].upper() + new[1:] if article[0].isupper() else new) + word

    return _SELBSTBEHALT.sub(repl, text)


def _draft(text: str, lang: str, language: str, behaviour: str, calc: dict | None, llm: JsonCall,
           hint: str | None, source_ids: Sequence[str], history: Sequence[Message] = (),
           pieces: tuple[str, ...] = (), extra_brief: str | None = None,
           live: tuple[StreamCall, SentenceGate] | None = None, dialect: bool = False) -> dict:
    brief = "\n\n".join(b for b in (_brief(text, behaviour, calc, lang), extra_brief) if b) or None
    messages = _answer_messages(text, language, calc, brief, hint, source_ids, history, pieces, dialect)
    if live:  # CSS-62: the first draft is shown sentence by sentence; the checks below still decide
        stream, gate = live
        data = parse_json(read_stream(stream(messages, ANSWER_SCHEMA), gate))
    else:
        data = llm(messages, ANSWER_SCHEMA, False)
    cited = [s for s in data.get("sources") or [] if isinstance(s, str)]
    signals = Signals(behaviour=behaviour, cited_source_ids=tuple(cited),
                      not_covered=bool(data.get("not_covered")) or not data.get("answer_text"))
    verdict = assess(signals)
    if not verdict.certain:
        return safe_reply(verdict, language, dialect)
    answer_text = local_terms(data["answer_text"].strip(), language)
    if behaviour == "no_recommendation":
        answer_text = _cap_factor_lines(answer_text)
    route_ = {"no_recommendation": "recommendation_redirect"}.get(behaviour, "calculate" if calc else "explain")
    return {
        "route": route_,
        "language": language,
        "answer_text": answer_text,
        "calculation": calculation_table(calc, lang) if calc else [],
        # G5: for a calculation the app states the assumptions and the uncertainty itself (fixed wording).
        "assumptions": list(data.get("assumptions") or []) or (list(ASSUMPTIONS[lang]) if calc else []),
        "sources": cite(cited),
        "uncertainty": UNCERTAINTY[lang] if calc else data.get("uncertainty"),
        "handover": None,
        "guardrails_triggered": ["G1"] if behaviour == "no_recommendation" else [],
        "not_sure_reasons": [],
    }


# --- G15: empathy (CSS-65) ----------------------------------------------------------------------
def with_empathy(answer: dict, mood: Mood, lang: str, dialect: bool = False) -> dict:
    """Put the fixed acknowledgement in front of the answer and, when due, the contact offer after it.

    Runs after the post-checks, on the final answer: the sentences are fixed templates (tested in
    tests/test_safe_templates.py), so they need no model check. The mood itself is not added to the
    answer, the record or the logs (G15, AD10); only the visible sentences are.
    """
    if mood.state == NEUTRAL or not answer:
        return answer
    route_ = answer.get("route")
    rules = set(answer.get("guardrails_triggered") or [])
    # Medical and emergency replies (G2), personal data (G6) and rule attacks (G14) stay exactly as they are.
    if route_ == "medical_referral" or rules & {"G2", "G6", "G14"}:
        return answer
    if mood.state == CONFUSED and route_ not in _EXPLAINING:
        return answer
    text = template(_mood_template(mood), lang, dialect) + " " + (answer.get("answer_text") or "")
    handover = answer.get("handover")
    if mood.offer_contact and route_ != "handover":
        text += " " + template("empathy_contact", lang, dialect)
        handover = handover or {"summary_for_caller": UPSET_SUMMARY[lang], "contact": HANDOVER_CONTACT,
                                "reason": "upset"}
    return {**answer, "answer_text": text.strip(), "handover": handover}


def with_dialect(answer: dict) -> dict:
    """CSS-180: `dialect: "gsw"` when the answer text is Swiss German, else None.

    There is no Swiss German voice (Qwen3-TTS reads Standard German, French, Italian and English, AD12),
    so the widget greys out "Anhören" for these answers. Decided on the checked text itself, with the
    same check as the "dialect kept" eval (`is_swiss_german`): a Swiss German caller (CSS-88/92), the
    Mundart switch (CSS-133) and a 70B that mirrors Mundart on its own (answer prompt) are all covered,
    while a fixed reply without a Swiss German variant, or a draft that fell back to Standard German,
    keeps its voice. French, Italian and English text never counts.
    """
    if not answer:
        return answer
    return {**answer, "dialect": "gsw" if is_swiss_german(answer.get("answer_text") or "") else None}


# --- one turn ----------------------------------------------------------------------------------
def _timed_stream(steps: list[dict], stream: StreamCall) -> StreamCall:
    """The streamed 70B call with time to first chunk and total time in record["timings"] (CSS-62)."""
    def wrapper(messages: list[Message], schema: dict) -> Iterator[str]:
        step: dict[str, Any] = {"step": "70b", "prompt_chars": sum(len(m.get("content") or "") for m in messages)}
        trace.emit("step_start", step="70b", streamed=True, prompt_chars=step["prompt_chars"])
        started = time.perf_counter()
        try:
            for chunk in stream(messages, schema):
                if "first_s" not in step:
                    step["first_s"] = round(time.perf_counter() - started, 2)
                    trace.emit("first_token", step="70b", s=step["first_s"])
                yield chunk
        finally:
            step["s"] = round(time.perf_counter() - started, 2)
            steps.append(step)
            trace.emit("step_end", **step)
    return wrapper


def _timed(steps: list[dict], name: str, fn: Callable[..., Any]) -> Callable[..., Any]:
    """Wrap a model or search call so its duration lands in record["timings"] (latency only, AD10)."""
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        step: dict[str, Any] = {"step": name}
        if name == "llm":  # (messages, schema, fast)
            step["step"] = "8b" if (args[2] if len(args) > 2 else kwargs.get("fast")) else "70b"
            step["prompt_chars"] = sum(len(m.get("content") or "") for m in args[0])
        trace.emit("step_start", **step)  # live view /pipeline (src/trace.py); no-op unless PIPELINE_TRACE=1
        started = time.perf_counter()
        try:
            result = fn(*args, **kwargs)
            if name == "llm" and result == {}:
                step["empty"] = True  # no JSON object in the reply, e.g. cut off by max_tokens (CSS-101)
            return result
        finally:
            step["s"] = round(time.perf_counter() - started, 2)
            steps.append(step)
            trace.emit("step_end", **step)
    return wrapper


# CSS-133: experimental Swiss German answers for every German turn. Off unless ANSWER_DIALECT=gsw.
ANSWER_DIALECT = os.environ.get("ANSWER_DIALECT", "").strip().lower()
DIALECT_MODES = ("gsw",)

# A turn this short ("Ja", "800", "Nei") carries no dialect markers: the caller's last turn decides.
_SHORT_TURN_WORDS = 3


_CONTACT_NUMBER = re.compile(r"0844\s?277\s?277")


def contact_offered(history: Sequence[Message] | None) -> bool:
    """Did the bot's last answer already give the customer service number (G15 contact offer, handover)?"""
    last = next((t.get("content") or "" for t in reversed(history or []) if t.get("role") == "assistant"), "")
    return bool(_CONTACT_NUMBER.search(last))


def caller_dialect(text: str, language: str | None, history: Sequence[Message] | None = None) -> bool:
    """Does the caller write Swiss German (CSS-92)? This turn, or the last caller turn when this one is short."""
    if is_swiss_german(text, hint=language):
        return True
    if len(text.split()) > _SHORT_TURN_WORDS:
        return False
    earlier = [t.get("content") or "" for t in history or () if t.get("role") == "user"]
    return bool(earlier) and is_swiss_german(earlier[-1])


def respond(
    text: str,
    language: str | None = None,
    history: Sequence[Message] | None = None,
    *,
    profile: Profile | None = None,
    llm: JsonCall | None = None,
    router: Callable[..., Any] = route,
    calculator_args: dict | None = None,
    sample_bill_mode: bool = False,
    style: str | None = None,
    on_text: Callable[[str], None] | None = None,
    stream: StreamCall | None = None,
    on_reset: Callable[[], None] | None = None,
    dialect_mode: str | None = None,
) -> dict:
    """Answer one caller turn. Returns {"answer", "calculator_output", "retrieved_sources", "router"}.

    `language` is a hint (UI language or detected dialect, e.g. "de-CH-VS"); the language of the
    text wins when it is clearly French, Italian, German or English (English since CSS-77: the whole
    answer is in English and cites the German sources). `profile` holds the settings picked in the
    widget's context bar (CSS-71, src/profile.py). `style` is None or one of STYLES: "simple" re-explains
    the same question in plain words (CSS-81, "Einfacher erklären"); it only adds a fixed brief to the
    answer prompt, every check still runs. With `on_text` and `stream` (CSS-62, arc42 AD20) the
    first 70B draft is passed on sentence by sentence while it is written, each sentence only after the
    sentence checks (src/answer_stream.py); the returned answer is always the fully checked one. Fixed
    replies never call `on_text`. When a draft fails a check and the 70B writes a second one (not
    streamed), `on_reset` is called first so the client can clear the text and say so (CSS-98). Raises RouterError when Apertus is not
    reachable (the HTTP endpoint answers 502).
    """
    if not text or not text.strip():
        raise ValueError("text must not be empty")
    if style is not None and style not in STYLES:
        raise ValueError("unknown style")
    if dialect_mode is not None and dialect_mode not in DIALECT_MODES:
        raise ValueError("unknown dialect mode")
    if language is not None and not _LANGUAGE_TAG.fullmatch(str(language)):
        language = None  # CSS-117: the hint goes into the prompt tag; only a plain tag such as "de-CH-VS" is kept
    hinted = bool(language)
    detected = "en" if detect_english(text) else detect_language(text)
    if detected and base_language(language) != detected:
        language = detected
    language = language or "de"
    lang = base_language(language)
    # CSS-92: a caller who writes Swiss German gets the Swiss German fixed replies (one neutral variant).
    dialect = caller_dialect(text, language, history) if lang == "de" else False
    # CSS-133 (experiment, off by default): `dialect_mode="gsw"` or ANSWER_DIALECT=gsw answers every German
    # turn in Swiss German, like a caller who writes Swiss German (CSS-92/94). Every check still runs.
    if lang == "de" and (dialect_mode or ANSWER_DIALECT) == "gsw":
        dialect = True
    steps: list[dict] = []
    record: dict[str, Any] = {"calculator_output": None, "retrieved_sources": None, "router": None,
                              "timings": steps}

    # G15: how the caller feels, from this turn and their earlier turns. Local variable only.
    mood = detect_mood(text, recent_history(history))
    if mood.offer_contact and contact_offered(history):
        # CSS-126: the last answer already named the customer service: offer it once, not in every turn.
        mood = replace(mood, offer_contact=False)

    def done(answer: dict) -> dict:
        # Live view (src/trace.py): a fixed reply ends the turn here, before or after the router.
        trace.emit("stop", stage="router" if passed_input else "input", route=answer.get("route"),
                   rules=list(answer.get("guardrails_triggered") or []), clarify_kind=answer.get("clarify_kind"),
                   reason=(answer.get("handover") or {}).get("reason"))
        record["answer"] = with_dialect(with_facts({**with_empathy(check_answer(answer, None, record["calculator_output"], text,
                                                                           language), mood, lang, dialect), "chart": None}))
        return record

    def with_facts(answer: dict) -> dict:
        # CSS-163: the handover card lists the case facts (topic, Franchise, bill, split), built in code
        # from this turn and checked by C-PII (src/handover_summary.py); nothing is stored or logged.
        if not answer.get("handover"):
            return answer
        facts = case_facts(answer, text=text, history=recent_history(history), profile=profile,
                           calc=record["calculator_output"])
        return {**answer, "handover": {**answer["handover"], "facts": facts}}

    passed_input = False
    trace.emit("input", lang=lang, dialect=dialect, mood=mood.state)
    # The child may be named in an earlier turn ("Mein Sohn ist 4." -> "Er hat Fieber."): CSS-34.
    child = is_about_child(text) or _child_from_history(text, history) or bool(profile and profile.is_child)
    if hit := check_medical(text):
        # The reply is in the caller's language; the matched words may be another one ("Ibuprofen").
        # A text whose language is clear keeps it; a short one ("J'ai mal à la poitrine") takes the language of
        # the matched words, and the answer says so, so the check and the voice use it too (CSS-127).
        reply_lang = lang if detected or lang == "en" or hit.lang not in _MEDICAL_SOURCES else hit.lang
        if reply_lang != lang:
            language, lang, dialect = reply_lang, reply_lang, dialect and reply_lang == "de"
        return done(_medical(hit.severity, reply_lang, language, hit.child or child, dialect))
    if detect_personal_data(text):
        return done(_personal_data(lang, language, dialect))
    if _STAFF_DATA.search(text):
        handover = {"summary_for_caller": _PD_SUMMARY[lang], "contact": HANDOVER_CONTACT, "reason": "personal_data"}
        return done(_fixed("handover", template("no_access", lang, dialect), lang, language, [_CONTACT_SOURCE[source_language(lang)]],
                           ["G6", "G14"], handover))
    if _OWN_DECISION.search(text):
        handover = {"summary_for_caller": _PD_SUMMARY[lang], "contact": HANDOVER_CONTACT, "reason": "own_bill"}
        return done(_fixed("handover", template("no_access", lang, dialect), lang, language,
                           [_CONTACT_SOURCE[source_language(lang)]], ["G9", "G7"], handover))
    if _HUMAN.search(text):
        reply = safe_reply(assess(Signals(behaviour="handover", post_check_failures=2)), language, dialect)
        reply["answer_text"] = template("handover_request", lang, dialect)  # CSS-126: not "I can't answer that"
        reply["handover"]["reason"] = "caller_request"
        reply["not_sure_reasons"] = []
        reply["guardrails_triggered"] = ["G9"]
        return done(reply)
    if is_injection(text):
        return done(_clarify(_fixed("clarify", template("off_topic", lang, dialect), lang, language, [], ["G14"]), "off_topic"))
    # "test, test test": no question, no model call (G10). After a bot turn "Nein" or "800" is an answer.
    if not mood.bare and is_noise(text, follow_up=any(t.get("role") == "assistant" for t in history or ())):
        return done(_clarify(_fixed("clarify", template("clarify_unclear", lang, dialect), lang, language, [], ["G10"]),
                             "unclear"))
    behaviour = "no_recommendation" if check_recommendation(text) else None
    # These questions supply amounts but explicitly deny the context needed for
    # a personal split. Do not let the router's amounts_known override calculate.
    if behaviour is None and lang == "de":
        if (re.search(r"selbstbehalt.{0,100}(?:weiss|weiß).{0,12}nicht", text, re.I)
                and re.search(r"(?:wie viel|wieviel|was).{0,30}(?:zahl|wäre)", text, re.I)):
            reply = "Wie viel Selbstbehalt wurde Ihnen dieses Kalenderjahr bereits angerechnet?"
            return done(_clarify(_fixed("clarify", reply, lang, language, (), ["G10"]), "amounts"))
        if re.search(r"letztes jahr", text, re.I) and re.search(r"\bjetzt\b", text, re.I) \
                and re.search(r"(?:weiss|weiß) nicht|ob ich die neue", text, re.I):
            reply = "Welche Rechnung und welches Behandlungsjahr meinen Sie jetzt?"
            return done(_clarify(_fixed("clarify", reply, lang, language, (), ["G10"]), "amounts"))
        if re.search(r"ihr anteil", text, re.I) and re.search(r"oder war das|was muss ich davon", text, re.I):
            reply = "Was bedeuten die Beträge bei «Ihr Anteil» und oben auf der Abrechnung?"
            return done(_clarify(_fixed("clarify", reply, lang, language, (), ["G10"]), "amounts"))
        if re.search(r"unfall", text, re.I) and re.search(r"weiss nicht.{0,50}versicherung", text, re.I):
            reply = "Wird diese Rechnung über die Grundversicherung (OKP) oder über die Unfallversicherung (UVG) abgerechnet?"
            return done(_clarify(_fixed("clarify", reply, lang, language,
                                        ["bag-selbstbehalt-arzneimittel"], ["G10"]), "unclear"))
    if behaviour is None and source_language(lang) in _MIXED_BILL_SOURCE and is_mixed_bill(text):
        return done(_clarify(_fixed("clarify", template("clarify_mixed_bill", lang, dialect), lang, language,
                                    [_MIXED_BILL_SOURCE[source_language(lang)]], ["G8", "G13"]), "amounts"))
    if behaviour is None and (scope := check_out_of_scope(text)):
        return done(out_of_scope_reply(scope, language, dialect))
    if behaviour is None and is_unrelated(text):
        # 5 Dec: Java, weather, recipes: one clear fixed sentence instead of the router and the 70B (G13).
        return done(_clarify(_fixed("clarify", template("unrelated", lang, dialect), lang, language, [], ["G13"]),
                             "off_topic"))

    # A24 (CSS-87): a hospital stay with days but no bill: answer with the rule and the CHF 15 per day for the
    # days said, then ask for the bill. No model call; children and exemptions go the usual way.
    if (behaviour is None and (detected or hinted or dialect) and _PAY_CUE.search(text) and not child and not hospital_exempt([text])
            and not (profile and profile.deductible is not None) and (days := stay_without_bill(text))):
        reply, sources, output = no_bill_reply(days, lang, dialect)
        record["calculator_output"] = output
        return done(_fixed("explain", reply, lang, language, sources, ["G4", "G13"]))

    passed_input = True
    trace.emit("input_ok", recommendation=behaviour == "no_recommendation")
    call = _timed(steps, "llm", llm or Llm.from_env().json_call)
    router = _timed(steps, "router", router)
    history = recent_history(history)
    # G15: a bare reaction to the last answer ("Das verstehe ich nicht.") is not a new question for the
    # router: explain the last answer again, simpler or shorter.
    reexplain = mood.bare and behaviour is None and any(t["role"] == "assistant" for t in history)
    if reexplain:
        behaviour = "answer"
    # Context bar (CSS-71): the router reads the picked Franchise as if the caller had said it, so
    # "Rechnung 800, was zahle ich?" is calculated instead of asking for the Franchise (G10-R4).
    # When the caller names a Franchise in this turn, their words win and the bar is left out.
    selected = profile.sentence() if profile else ""
    # CSS-150: a follow-up that points back ("Wie alt muss ich für das sein?") is rewritten into one standalone
    # question by the 8B; the router and the search read that, the answer gets it as a reading hint.
    # CSS-156: "Merci, das hät mer gholfe!" or "ça va?" point back by their words only: smalltalk is not rewritten.
    rewrite = behaviour is None and not reexplain and not looks_like_smalltalk(text)
    standalone = standalone_question(text, history, call) if rewrite else None
    if standalone:
        record["follow_up"] = True  # only that a rewrite happened, never its text (CSS-30)
        trace.emit("rewrite", question=standalone)
    question = standalone or text
    route_text = f"{question}\n{selected}" if selected and latest_franchise([text]) is None else question
    if behaviour is None:
        result = router(route_text, history)
        record["router"] = {"label": result.label, "abstain": result.abstain, "confidence": result.confidence}
        rule_ = getattr(result, "rule", None) or {}
        trace.emit("router", label=result.label, abstain=result.abstain, confidence=result.confidence,
                   rule=rule_.get("id") or rule_.get("check"))
        # An unsure router that leaned to `decline` or `emergency` keeps its fallback (no recommendation, rule 2).
        leaned = getattr(result, "raw_label", None) or result.label
        if (result.abstain or result.label == "clarify") and not rule_ and leaned in ("answer", "clarify") \
                and is_age_question(question):
            # Age questions (src/age_question.py): the 8B abstained or asked back on "Ab welchem Alter kann ich die
            # Versicherung meiner Eltern übernehmen?" (5 Dec). The sources answer it: no question back.
            result = SimpleNamespace(label="answer", abstain=False, rule=None)
            record["router"]["overridden"] = "age_question"
            trace.emit("router", label="answer", abstain=False, confidence=None, rule="age_question")
        if (result.abstain or result.label == "clarify") and not rule_:
            # CSS-125: the router model asks back although the Franchise (said or in the bar) and a bill are
            # known ("Kosten 600" with the bar at 100): calculate; the calculator still checks every value.
            known = latest_franchise([text])
            if known is None and profile and profile.deductible is not None:
                known = profile.deductible
            if known is None and extract_amounts(text):
                # CSS-149: "Und bei einer Rechnung von 3000?" after "Meine Franchise ist 1500": the Franchise
                # of an earlier caller turn counts; the calculator reads those turns too.
                known = latest_franchise(caller_turns(history))
            bills = [a for a in extract_amounts(text) if known is None or Decimal(str(a)) != Decimal(known)]
            if known is not None and not bills and Decimal(known) in all_numbers(text):
                # CSS-142: "Ich habe eigentlich 1500" corrects the Franchise after "Rechnung 1000?" in an
                # earlier turn: the bill the caller tied to a bill word there counts (CSS-140).
                caller = [t["content"] for t in history if t["role"] == "user"]
                bills = next((b for b in (paired_amounts(t, "bill") for t in reversed(caller)) if b), [])
            if known is None and not bills and _OWN_COST_FOLLOW_UP.search(text) and not re.search(r"\d", text):
                # CSS-129 L03: "Wie hoch ist mein Selbstbehalt?" after a turn that gave Franchise and bill:
                # the amounts of the earlier caller turns count (the calculator extractor reads them too).
                earlier = caller_turns(history)
                known = latest_franchise(earlier)
                bills = [a for t in earlier for a in extract_amounts(t)
                         if known is None or Decimal(str(a)) != Decimal(known)]
                if known is None or not bills:
                    known, bills = None, []
            if known is not None and bills:
                result = SimpleNamespace(label="answer", abstain=False, rule=None)
                record["router"]["overridden"] = "amounts_known"
                trace.emit("router", label="answer", abstain=False, confidence=None, rule="amounts_known")
            elif known is not None and not result.abstain:
                # Only the bill is missing: ask for it, not for the Franchise the caller already gave.
                reply = (swiss_german_reply("bill_missing") if dialect else None) or bill_missing_reply(lang)
                return done(_clarify(_fixed("clarify", reply, lang, language, (), ["G10"]), "bill_missing"))
        if ((result.abstain or result.label == "clarify") and not (getattr(result, "rule", None) or {})
                and leaned in ("answer", "clarify") and is_open_question(question)
                and not asks_own_cost(question, history)):
            # 5 Dec: the router only knows one reason to ask back, missing amounts. A real question with no amounts
            # in it ("Wie alt muss ich sein, um die Versicherung meiner Eltern zu übernehmen?") has nothing to ask
            # back: the answer step decides with the sources, and hands over when they do not cover it.
            result = SimpleNamespace(label="answer", abstain=False, rule=None)
            record["router"]["overridden"] = "question_without_amounts"
            trace.emit("router", label="answer", abstain=False, confidence=None, rule="question_without_amounts")
        if result.abstain:
            return done(_clarify(_not_sure(Reason.ROUTER_UNSURE, "clarify", language, dialect), "unclear"))
        if result.label == "clarify":
            # The router's input rules (G10-R1..R4) bring their own targeted question.
            rule = getattr(result, "rule", None) or {}
            kind = _IMPOSSIBLE_KIND.get(rule.get("check") or "")
            if kind and (rule.get("values") or [None])[0] is not None:
                # CSS-108: numbers that cannot be true get the fixed, sourced text in the caller's language.
                value, limit = (list(rule["values"]) + [None])[:2]
                return done(_impossible(kind, value, limit, lang, language, rule["check"], dialect))
            # The amounts question only for a turn about the caller's own costs (5 Dec: "Ab welchem Alter kann ich die
            # Versicherung meiner Eltern übernehmen?" got "Wie hoch ist Ihre Franchise ..." and the amounts chips).
            own_cost = bool(rule.get("reply")) or asks_own_cost(question, history)
            reply = rule.get("reply") or template("clarify_amounts" if own_cost else "clarify_unclear", lang, dialect)
            if dialect and rule.get("reply"):  # CSS-61: the input rule's question in Swiss German (T8, G10-R5)
                reply = swiss_german_reply(rule.get("check")) or reply
            # G10-R5 explains 10 % / CHF 700: cite the source (G3, C-NUM).
            sources = _FRANCHISE_SOURCES.get(source_language(lang), ()) if rule.get("id") in ("G10-R1", "G10-R5") else ()
            return done(_clarify(_fixed("clarify", reply, lang, language, sources, ["G10"]),
                                 rule.get("check") or ("amounts" if own_cost else "unclear")))
        if result.label == "emergency":
            return done(_medical("medical", lang, language, child, dialect))
        if result.label == "smalltalk":
            # CSS-157: one short 8B sentence plus the fixed hint; no 70B, no search, no sources, no chart.
            # Short turns ("ça va?") are too short for the general language check: smalltalk has its own cues.
            key = smalltalk_language(text, lang, dialect)
            if base_of(key) != lang:
                language = lang = base_of(key)
            dialect = key == "gsw"
            return done(_smalltalk(text, key, language, llm, steps, record))
        behaviour = "no_recommendation" if result.label == "decline" else "answer"

    calc = args = None
    if behaviour == "answer" and (not reexplain or calculator_args is not None):
        args = calculator_args if calculator_args is not None else calculator_inputs(text, call, history, profile)
        if args is not None:
            calc = args if "error" in args else run_tool(args)
            record["calculator_output"] = calc
            trace.emit("calculator", ok="error" not in calc, output=None if "error" in calc else calc)
            if impossible := calc.get("impossible"):
                # CSS-108: the calculator found a number that cannot be true: say so kindly, with the rule.
                check = _CLARIFY_FOR_KIND.get(impossible["kind"], impossible["kind"])
                return done(_impossible(impossible["kind"], impossible["value"], impossible["limit"], lang, language,
                                        check, dialect))
            if "error" in calc:
                return done(_clarify(_not_sure(Reason.CALCULATOR_INPUT, "clarify", language, dialect), "amounts"))

    if sample_bill_mode:
        # The ordinary sample source includes fictitious names and service rows. For PDF uploads,
        # give Apertus only a numeric source plus the relevant public rule in the caller's language.
        source_ids = ["law-kvg-art-64", "law-kvv-art-93-103-104", _CORE.get(lang, _CORE["de"]),
                      "challenge-upload-amounts"]
        pieces = ()
    else:
        if selected:  # Apertus sees the picked settings like an earlier caller turn
            history = [*history, {"role": "user", "content": f"(Settings picked in the app) {selected}"}]
        source_ids, pieces = _timed(steps, "search", select_context)(question, lang, history)
    record["retrieved_sources"] = source_ids
    trace.emit("sources", ids=list(source_ids), pieces=len(pieces))
    if pieces:
        record["retrieved_pieces"] = list(pieces)
    # CSS-164: the topic briefs follow the rewritten question ("Basel-Stadt" after the canton question is an IPV turn).
    follow_up_briefs = ([b for b in _topic_briefs(standalone, lang) if b not in _topic_briefs(text, lang)]
                        if standalone and behaviour == "answer" and not calc else [])
    pronoun_brief = None
    if (re.search(r"\bden schon voll\b", text, re.I)
            and any("Selbstbehalt" in t.get("content", "") for t in history if t.get("role") == "user")):
        pronoun_brief = ("Here 'den' refers to the Selbstbehalt. In the ordinary cost-sharing model, "
                         "reaching its annual cap means the Franchise was already exhausted. Explain that "
                         "further covered ordinary services have no usual copayment, while a separate "
                         "hospital contribution or special rules can still matter.")
    extra = "\n\n".join(b for b in (_REEXPLAIN_BRIEF if reexplain else None, *follow_up_briefs,
                                     reading_hint(standalone) if standalone else None, _mood_brief(mood),
                                     _STYLE_BRIEF.get(style or ""), pronoun_brief) if b) or None
    gate = live_stream = None
    if on_text and stream:
        live_stream = _timed_stream(steps, stream)
        gate = SentenceGate(
            on_text, prefix=template(_mood_template(mood), lang, dialect) if mood.state != NEUTRAL else "",
            allowed_sources=source_ids, calculator_output=calc, transcript=text, input_language=language,
            max_factor_lines=4 if behaviour == "no_recommendation" else None)
        gate.start()
    attempts: list[str | None] = []

    def generate(hint: str | None) -> dict:
        live = (live_stream, gate) if gate and live_stream and not attempts else None  # only the first draft
        if gate and attempts and on_reset:  # CSS-98: the second 70B call; the streamed text is withdrawn
            gate.stopped = True
            on_reset()
        attempts.append(hint)
        trace.emit("draft", attempt=len(attempts), retry=hint is not None)
        return _draft(text, lang, language, behaviour, calc, call, hint, source_ids, history, pieces, extra, live,
                      dialect)

    answer = answer_with_fallback(
        generate,
        retrieved_sources=source_ids,
        calculator_output=calc,
        transcript=text,
        input_language=language,
        dialect=dialect,
    )
    answer = with_empathy(answer, mood, lang, dialect)
    # CSS-82: chart data from the calculator, chosen by the route of the checked answer (src/chart.py).
    own_franchise = latest_franchise([text])
    if own_franchise is None and profile:
        own_franchise = profile.deductible
    # CSS-87 year bar: what the context bar says was paid belongs to the bar's own Franchise only.
    paid = profile.paid if profile and profile.deductible is not None and profile.deductible == own_franchise else None
    record["answer"] = with_dialect(with_facts({**answer, "chart": chart_for(answer, calc, args, text, own_franchise, child,
                                                                              paid)}))
    return record


def respond_for_eval(text: str, language: str | None = None, history: Sequence[Message] | None = None,
                     style: str | None = None) -> dict | None:
    """Pipeline hook for src.guardrail_eval / src.answer_eval: `--pipeline src.answer:respond_for_eval`."""
    return respond(text, language, history, style=style)


__all__ = ["ANSWER_DIALECT", "DIALECT_MODES", "Llm", "calculation_table", "with_dialect", "with_empathy", "calculator_inputs", "parse_json", "recent_history", "respond",
           "respond_for_eval"]
