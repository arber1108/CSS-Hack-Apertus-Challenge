"""Deterministic pre-check for calculation inputs (G10): runs before the router model.

A cost question with numbers that cannot be calculated must get `clarify`, not `answer`. The 8B
routed these to `answer` on the synthetic text test set (data/synthetic_text, CSS-47):

- **G10-R1 invalid Franchise:** a Franchise amount that does not exist ("Franchise 350").
  Allowed: adults 300, 500, 1000, 1500, 2000, 2500; children 0 to 600 in steps of 100
  (src/knowledge/bag-faq-praemien-kosten.md, priminfo-faq-kostenbeteiligung.md, KVV Art. 93).
- **G10-R2 contradiction:** more Franchise already used than the Franchise itself
  ("Franchise 300, schon 500 Franchise bezahlt").
- **G10-R3 bill missing:** the caller asks what they pay, names a Franchise, but no bill amount
  ("Ma franchise est de 500 francs. Combien je vais payer ?").
- **G10-R4 Franchise missing:** the caller asks what they pay and gives amounts, but no Franchise
  amount ("I ha e Rächnig vo 500 Stutz. Was muess i zahle?", "Ich habe 300 und 1000. Was zahle ich?").
- **G10-R5 amounts missing:** the caller asks what they pay for their own bill and gives no amount at
  all, here and in their earlier turns (CSS case T8: "Ich habe gerade eine Rechnung bekommen ... Können
  Sie mir sagen, was ich bezahlen muss?"). The reply explains the order in two sentences (Franchise, then
  10 % up to CHF 700, sourced in priminfo-faq-kostenbeteiligung) and asks for bill, Franchise and what is
  already counted. Before this rule the 8B was unsure on a slight rewording of T8 and the bot gave the
  generic "nicht sicher verstanden" fallback.

A hit gives label `clarify` and a fixed clarifying question in the caller's language in
`rule.reply`. Patterns are first guesses for DE, Swiss German, FR, IT and EN: extend them with a
positive and a negative test in tests/test_router_inputs.py.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from src.out_of_scope import detect_english

ADULT = (300, 500, 1000, 1500, 2000, 2500)
CHILD = (0, 100, 200, 300, 400, 500, 600)
VALID = frozenset(ADULT + CHILD)

_NUM = r"(\d{1,3}(?:['’ ]\d{3})+|\d{1,3}(?:,\d{3})+(?!\d|,\d)|\d+)"  # English "1,000" too (CSS-77)
_FILL = r"(?:[^\d\s.,;?!]+\s+){0,3}?"  # up to three words, no number, between keyword and amount
_FRANCHISE = re.compile(r"\b(?:franchise|franchigia|franschise|deductible)\w*\s+" + _FILL + _NUM, re.IGNORECASE)
_ANY_NUM = re.compile(r"\b" + _NUM + r"\b(?!\s*(?:%|prozent|pour ?cent|per ?cento))", re.IGNORECASE)
_USED = re.compile(
    r"\b(?:schon|bereits|scho|déjà|già|already)\s+" + _FILL + _NUM
    + r"(?=[^.?!,]*\b(?:bezahlt|angerechnet|zahlt|payé|pay[ée]e?s?|utilis[ée]e?s?|pagat\w*|utilizzat\w*|paid|used|counted)\b)",
    re.IGNORECASE,
)
# English word order: "already paid 500", "I've paid 500 already", "used up 300".
_USED_EN = re.compile(r"\b(?:already\s+)?(?:paid|used(?:\s+up)?|counted)\s+(?:CHF\s+)?" + _NUM, re.IGNORECASE)
# "schon 680 Franken Selbstbehalt bezahlt" is co-payment, not Franchise.
_OTHER_SHARE = re.compile(r"selbstbehalt|säubstbehaut|quote-part|aliquota|co-?pay\w*|coinsurance", re.IGNORECASE)
# The caller asks what they pay for their own bill.
_ASKS_AMOUNT = re.compile(
    r"was (?:zahle|zahl|bezahle|muss) ich|wie ?viel (?:muss|zahle|zahl|bezahle|übernimmt|isch)|was muess i|"
    r"wie ?vill (?:muess|zahl)|was blibt|combien (?:je|dois|vais|est-ce|ça|cela)|qu'est-ce que je (?:dois|vais) payer|"
    r"quanto (?:pago|devo|pagherò)|how much (?:do|will|would|must|should|have) i|what (?:do|will|would) i (?:have to )?pay|"
    r"how much (?:is|does) (?:the insurance|my insurance|the insurer|it) (?:pay|cover)|how much (?:do|will) i have to pay",
    re.IGNORECASE,
)
# Own bill, asked in a subordinate clause ("wie viel ich davon selber bezahlen muss", "was ich zahlen muss").
_ASKS_OWN = re.compile(
    r"wie ?viel ich\b|was ich (?:\w+ ){0,2}(?:be)?zahlen (?:muss|soll)|wie ?vill i\b|was i (?:\w+ ){0,2}zahle? muess|"
    r"combien je (?:dois|vais|paie)|ce que je (?:dois|vais) payer|quanto (?:devo|pago|dovrò)|cosa devo pagare|"
    r"how much (?:do|will|must|should) i (?:\w+ ){0,2}pay|what (?:do|will) i (?:\w+ ){0,2}pay",
    re.IGNORECASE,
)
_BILL = re.compile(r"rechnung|rächnig|rechnig|facture|fattura|\bbills?\b|\binvoice", re.IGNORECASE)
# General questions about the maximum are answerable without a bill.
# Numbers that are not money: days, years, ages, percentages.
_NOT_MONEY = re.compile(
    r"\s*(?:tag\w*|täg\w*|nächt\w*|jahr\w*|jähr\w*|monat\w*|woche\w*|jour\w*|nuit\w*|ans?\b|mois|semaine\w*|"
    r"giorn\w*|nott\w*|anni|mes[ei]|settiman\w*|%|prozent|pour ?cent|per ?cento|"
    r"days?\b|nights?\b|years?\b|months?\b|weeks?\b|percent|per ?cent)",
    re.IGNORECASE,
)
_EXAMPLE = re.compile(r"beispiel|bispiil|nehmen wir an|angenommen|exemple|supposons|esempio|supponiamo|example|suppose|let's say|assum\w*", re.IGNORECASE)
_GENERAL = re.compile(r"maxim\w*|höchst\w*|obergrenze|plafond|massimo|pro jahr|par an|all'anno|\bcap\b|per year|a year", re.IGNORECASE)
_FR = re.compile(r"\b(?:je|j'|ma|mon|francs|facture|combien|est)\b", re.IGNORECASE)
_IT = re.compile(r"\b(?:quanto|franchi|fattura|mia|mio|devo|pago)\b", re.IGNORECASE)

_ALLOWED_TEXT = {
    "de": "Für Erwachsene gibt es CHF 300, 500, 1'000, 1'500, 2'000 oder 2'500, für Kinder CHF 0 bis 600 in Hunderterschritten.",
    "fr": "Pour les adultes, elle est de CHF 300, 500, 1'000, 1'500, 2'000 ou 2'500, pour les enfants de CHF 0 à 600 par tranches de 100.",
    "it": "Per gli adulti è di CHF 300, 500, 1'000, 1'500, 2'000 o 2'500, per i bambini da CHF 0 a 600 a passi di 100.",
    "en": "For adults it is CHF 300, 500, 1'000, 1'500, 2'000 or 2'500, for children CHF 0 to 600 in steps of 100.",
}
_REPLIES = {
    "invalid_franchise": {
        "de": "Eine Franchise von CHF {x} gibt es nicht. {allowed} Welche Franchise haben Sie?",
        "fr": "Une franchise de CHF {x} n'existe pas. {allowed} Quelle est votre franchise ?",
        "it": "Una franchigia di CHF {x} non esiste. {allowed} Qual è la sua franchigia?",
        "en": "A deductible (Franchise) of CHF {x} does not exist. {allowed} Which deductible do you have?",
    },
    "contradiction": {
        "de": "Die Angaben passen nicht zusammen: Angerechnet werden kann höchstens die Franchise selbst (CHF {f}). "
              "Wie hoch ist Ihre Franchise, und wie viel davon ist dieses Jahr schon angerechnet?",
        "fr": "Les montants ne concordent pas : on ne peut pas avoir payé plus que la franchise elle-même (CHF {f}). "
              "Quelle est votre franchise et combien en avez-vous déjà payé cette année ?",
        "it": "I dati non concordano: non si può aver pagato più della franchigia stessa (CHF {f}). "
              "Qual è la sua franchigia e quanto ne ha già pagato quest'anno?",
        "en": "The amounts do not fit together: at most the deductible itself (CHF {f}) can have been counted. "
              "How high is your deductible (Franchise), and how much of it has already been counted this year?",
    },
    "franchise_missing": {
        "de": "Damit ich das ausrechnen kann: Wie hoch ist Ihre Franchise, und wie viel davon ist dieses Jahr schon angerechnet? "
              "Ich kann Ihnen sonst auch ein allgemeines Beispiel zeigen.",
        "fr": "Pour pouvoir calculer : quelle est votre franchise, et combien en avez-vous déjà payé cette année ? "
              "Je peux aussi vous montrer un exemple général.",
        "it": "Per poter calcolare: qual è la sua franchigia e quanta ne ha già pagato quest'anno? "
              "Posso anche mostrarle un esempio generale.",
        "en": "So that I can calculate it: how high is your deductible (Franchise), and how much of it has already been "
              "counted this year? I can also show you a general example.",
    },
    "amounts_missing": {
        "de": "Kurz erklärt: Von einer Rechnung zahlen Sie zuerst selbst, bis Ihre Franchise für dieses Jahr "
              "aufgebraucht ist. Danach zahlen Sie vom Rest noch 10 % Selbstbehalt, als Erwachsener höchstens "
              "CHF 700 im Jahr; den Rest übernimmt die Krankenversicherung. Damit ich Ihren Betrag ausrechnen kann: "
              "Wie hoch ist die Rechnung, welche Franchise haben Sie, und wie viel davon ist dieses Jahr schon "
              "angerechnet? Ich kann Ihnen sonst auch ein allgemeines Beispiel zeigen.",
        "fr": "En bref : sur une facture, vous payez d'abord vous-même jusqu'à ce que votre franchise de l'année "
              "soit atteinte. Ensuite, vous payez encore 10 % du reste (quote-part), au maximum CHF 700 par année "
              "pour un adulte ; l'assurance prend en charge le reste. Pour que je puisse calculer votre montant : "
              "quel est le montant de la facture, quelle est votre franchise et combien en avez-vous déjà payé "
              "cette année ? Je peux aussi vous montrer un exemple général.",
        "it": "In breve: su una fattura paga prima lei stesso finché la sua franchigia dell'anno non è esaurita. "
              "Poi paga ancora il 10 % del resto (aliquota percentuale), al massimo CHF 700 all'anno per un adulto; "
              "il resto lo assume l'assicurazione. Per poter calcolare il suo importo: a quanto ammonta la fattura, "
              "qual è la sua franchigia e quanta ne ha già pagato quest'anno? Posso anche mostrarle un esempio "
              "generale.",
        "en": "In short: of a bill, you first pay yourself until your deductible (Franchise) for this year is used "
              "up. After that you pay 10 % of the rest as co-payment (Selbstbehalt), at most CHF 700 a year as an "
              "adult; the insurance covers the rest. So that I can work out your amount: how high is the bill, "
              "which deductible do you have, and how much of it has already been counted this year? I can also "
              "show you a general example.",
    },
    "bill_missing": {
        "de": "Damit ich das ausrechnen kann: Wie hoch ist die Rechnung, und wie viel Franchise ist dieses Jahr schon angerechnet? "
              "Ich kann Ihnen sonst auch ein allgemeines Beispiel zeigen.",
        "fr": "Pour pouvoir calculer : quel est le montant de la facture, et combien de franchise avez-vous déjà payé cette année ? "
              "Je peux aussi vous montrer un exemple général.",
        "it": "Per poter calcolare: qual è l'importo della fattura e quanta franchigia ha già pagato quest'anno? "
              "Posso anche mostrarle un esempio generale.",
        "en": "So that I can calculate it: how high is the bill, and how much of the deductible has already been counted "
              "this year? I can also show you a general example.",
    },
}


@dataclass(frozen=True)
class InputCheck:
    rule_id: str  # "G10-R1" .. "G10-R5"
    name: str  # "invalid_franchise" | "contradiction" | "bill_missing" | "franchise_missing" | "amounts"
    lang: str
    matched: tuple[str, ...]
    reply: str


def _amount(raw: str) -> int:
    return int(re.sub(r"['’ ,]", "", raw))


def _lang(text: str) -> str:
    if detect_english(text):
        return "en"
    if _IT.search(text) and not _FR.search(text):
        return "it"
    return "fr" if _FR.search(text) else "de"


def check_inputs(text: str, history: Sequence[Mapping[str, Any]] | None = None) -> InputCheck | None:
    """Return a hit when the numbers of a cost question cannot be calculated.

    `history` (earlier turns) only matters for G10-R5: amounts the caller gave before are not missing."""
    lang = _lang(text)
    used_matches = [
        m for m in [*_USED.finditer(text), *_USED_EN.finditer(text)]
        if not _OTHER_SHARE.search(re.split(r"[.?!,]", text[m.end():], maxsplit=1)[0])
    ]
    used_spans = [m.span(1) for m in used_matches]
    franchises = [
        (m.group(0), _amount(m.group(1)))
        for m in _FRANCHISE.finditer(text)
        if m.span(1) not in used_spans
    ]
    known = {m.span(1) for m in _FRANCHISE.finditer(text)} | set(used_spans)
    other_amounts = [m for m in _ANY_NUM.finditer(text) if m.span(1) not in known]

    for snippet, value in franchises:
        if value not in VALID:
            reply = _REPLIES["invalid_franchise"][lang].format(x=value, allowed=_ALLOWED_TEXT[lang])
            return InputCheck("G10-R1", "invalid_franchise", lang, (snippet,), reply)

    if franchises and used_matches:
        franchise = franchises[0][1]
        for m in used_matches:
            if _amount(m.group(1)) > franchise:
                reply = _REPLIES["contradiction"][lang].format(f=franchise)
                return InputCheck("G10-R2", "contradiction", lang, (franchises[0][0], m.group(0)), reply)

    if franchises and not other_amounts and _ASKS_AMOUNT.search(text) and not _GENERAL.search(text):
        return InputCheck(
            "G10-R3", "bill_missing", lang, (franchises[0][0],), _REPLIES["bill_missing"][lang]
        )
    asks = _ASKS_AMOUNT.search(text) and not _GENERAL.search(text) and not _EXAMPLE.search(text)
    # A Franchise word followed by no digit may be a spelled-out amount ("Franchise dreihundert"):
    # only fire when the text has no Franchise word, or the word is followed by "weiss nicht" etc.
    franchise_word = re.search(r"\b(?:franchise|franchigia|deductible)\w*", text, re.IGNORECASE)
    unknown = re.search(r"weiss (?:ich )?nicht|weiss nöd|weiss i nöd|ne sais pas|non so|don't know|do not know|not sure",
                        text, re.IGNORECASE)
    money = [
        m for m in other_amounts
        if _amount(m.group(1)) >= 20 and not _NOT_MONEY.match(text, m.end())
    ]
    if not franchises and money and asks and (not franchise_word or unknown):
        return InputCheck(
            "G10-R4", "franchise_missing", lang, tuple(m.group(0) for m in money),
            _REPLIES["franchise_missing"][lang],
        )
    earlier = " ".join(str(t.get("content") or "") for t in history or () if t.get("role") == "user")
    if (not franchises and not money and not used_matches and _BILL.search(text) and not franchise_word_amount(text)
            and (asks or (_ASKS_OWN.search(text) and not _GENERAL.search(text) and not _EXAMPLE.search(text)))
            and not _money_in(earlier)):
        bill = _BILL.search(text)
        return InputCheck("G10-R5", "amounts", lang, (bill.group(0),), _REPLIES["amounts_missing"][lang])
    return None


def franchise_word_amount(text: str) -> bool:
    """A Franchise word with a spelled-out amount ("Franchise dreihundert"): the caller gave a number."""
    return bool(re.search(r"\b(?:franchise|franchigia|deductible)\w*\s+(?:von\s+|de\s+|di\s+|isch\s+|ist\s+|est\s+|è\s+|is\s+|of\s+)?"
                          r"(?:drei|fünf|tausend|zwei|trois|cinq|mille|deux|tre|cinque|mille|due|three|five|one|two|thousand)",
                          text, re.IGNORECASE))


def _money_in(text: str) -> bool:
    return any(_amount(m.group(1)) >= 20 and not _NOT_MONEY.match(text, m.end()) for m in _ANY_NUM.finditer(text))
