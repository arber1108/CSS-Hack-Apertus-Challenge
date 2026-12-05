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

- **G10-R6 Selbstbehalt over the cap** (CSS-108): the caller says they paid more Selbstbehalt in a
  year than the cap of CHF 700 ("Ich habe 900 Franken Selbstbehalt bezahlt"; KVV Art. 103).
- **G10-R7 own share over the bill** (CSS-108): the caller names a bill and an own share above it
  ("Die Rechnung ist 200 Franken, ich soll 300 Franken selber zahlen").
- **G10-R8 negative amount** (CSS-108): "Rechnung -200 Franken", "eine Franchise von minus 300".

R1, R2 and R6 to R8 answer with the fixed, sourced texts of `IMPOSSIBLE` in src/safe_templates.py
(kind and factual: the rule, its source, one question back). The same rules run once more in the
calculator path (src/calculator.py `impossible_input`) for amounts the extractor finds.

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
from src.safe_templates import impossible_reply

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

# --- CSS-108: numbers that cannot be true ---
_CUR = r"(?:CHF|SFr\.?|Fr\.)"
_UNIT = r"(?:franken|franke|stutz|francs?|franchi|chf|fr\.)"
_COPAY = r"(?:selbstbehalt|säubstbehaut|selbschtbehalt|quote-part|quote part|aliquota(?: percentuale)?|co-?pay(?:ment)?)"
_COPAY_AMOUNT = re.compile(
    r"\b" + _COPAY + r"\w*\s+(?:(?:von|vo|de|di|of|in|was|war|isch|ist|est|è|is|à|a|totale?|total)\s+){0,2}(?:"
    + _CUR + r"\s*)?" + _NUM
    + r"|(?:" + _CUR + r"\s*)?" + _NUM + r"\s*(" + _UNIT + r")?\s+(?:(?:an|de|di|of|in|als|as|d')\s*)?" + _COPAY,
    re.IGNORECASE,
)
# Said as paid already this year; a general question ("maximal 1000, richtig?") has no such word.
_PAID = re.compile(r"bezahlt|gezahlt|\bzahlt|\bzalt|gehabt|payée?s?|pagat\w*|\bpaid|already|schon|bereits|\bscho\b|déjà|già",
                   re.IGNORECASE)
_SUPPLEMENTARY = re.compile(r"zusatz|complémentaire|complementare|supplementary", re.IGNORECASE)
_BILL_AMOUNT = re.compile(
    r"(?:\b\w*(?:rechnung|rächnig|rechnig)|\bfacture|\bfattura|\bbill|\binvoice)\w*\s+"
    r"(?:(?:von|vo|de|di|da|of|über|uber|for|à|ist|isch|est|è|is|was|war|mit|with|beträgt|s'élève|ammonta|a|à)\s+){0,2}"
    r"(?:" + _CUR + r"\s*)?" + _NUM
    + r"|(?:" + _CUR + r"\s*)?" + _NUM + r"\s*(" + _UNIT + r")?[- ]?(?:\w*rechnung|rächnig|facture|fattura|bill|invoice)",
    re.IGNORECASE,
)
_AMT = r"(?:" + _CUR + r"\s*)?" + _NUM
_SHARE_AMOUNT = re.compile(
    r"\b(?:ich|i)\s+(?:muss|soll|söll|muess|zahle|zahl)\s+(?:(?:davon|dafür|jetzt|nun|aber|noch|dann|trotzdem)\s+){0,2}"
    + _AMT + r"\s*(" + _UNIT + r")?\s+(?:(?:davon|dafür|jetzt|noch)\s+)?(?:selber|selbst|sälber|säuber|be)?\s*zahl"
    r"|\b(?:selber|selbst|sälber|säuber)\s+(?:(?:zahlen|bezahlen|zahle)\s+)?(?:(?:muss|soll|söll|muess)\s+)?" + _AMT
    + r"|\b(?:eigenanteil|kostenbeteiligung|eigene[rn]?\s+anteil)\s+(?:(?:von|vo|ist|isch|beträgt|wäre|of|is)\s+){0,2}" + _AMT
    + r"|\b(?:je dois payer|je paie|je paye|je vais payer|ma part (?:est|serait) de|ma participation(?: aux coûts)? "
    r"(?:est|serait) de)\s+(?:moi-même\s+)?" + _AMT
    + r"|\b(?:devo pagare|pago io|la mia parte (?:è|sarebbe) di)\s+(?:io\s+)?" + _AMT
    + r"|\b(?:i (?:have to|must|should|need to|will) pay|my (?:own )?share (?:is|would be))\s+(?:myself\s+)?" + _AMT,
    re.IGNORECASE,
)
_NEGATIVE = re.compile(
    r"(?:(?<=\s)|^|(?<=[(:=]))[-−](?:" + _CUR + r"\s*)?" + _NUM + r"(?!\s*%)"
    r"|" + _CUR + r"\s*[-−]\s?" + _NUM
    + r"|\b(?:von|vo|ist|isch|beträgt|de|est|di|è|of|is|was|war)\s+(?:minus|moins|meno)\s+(?:" + _CUR + r"\s*)?" + _NUM,
    re.IGNORECASE,
)
_YEAR = re.compile(r"(?:19|20)\d\d")


def _amount_of(m: re.Match) -> tuple[int, tuple[int, int]] | None:
    """The amount of a match with one or two _NUM groups (and an optional unit group)."""
    for i in range(1, (m.re.groups or 0) + 1):
        raw = m.group(i)
        if raw and re.fullmatch(_NUM, raw):
            return _amount(raw), m.span(i)
    return None


def _is_year(m: re.Match, raw_span: tuple[int, int]) -> bool:
    raw = m.string[raw_span[0]:raw_span[1]]
    return bool(_YEAR.fullmatch(raw)) and not re.search(_CUR + "|" + _UNIT, m.group(0), re.IGNORECASE)


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.?!;])\s+", text) if s.strip()]

_REPLIES = {
    "franchise_missing": {
        "de": "Damit ich das ausrechnen kann: Wie hoch ist Ihre Franchise, und wie viel davon ist dieses Jahr schon angerechnet? "
              "Ich kann Ihnen sonst auch ein allgemeines Beispiel zeigen.",
        # CSS-61: one neutral written Swiss German variant (polite "Si"), same numbers as "de". "Rechnung" and
        # "angerechnet" stay as written in standard German: the T8 check looks for them.
        "gsw": "Damit ich das cha usrächne: Wie höch isch Ihri Franchise, und wie vill devo isch das Jahr scho "
               "angerechnet? Ich cha Ihne susch au es allgemeins Biispiel zeige.",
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
        "gsw": "Churz erklärt: Vo ere Rechnung zahled Si zersch sälber, bis Ihri Franchise für das Jahr "
               "ufbrucht isch. Dänn zahled Si vom Rescht no 10 % Selbstbehalt, als Erwachsene höchstens "
               "CHF 700 im Jahr; de Rescht übernimmt d Chrankeversicherig. Damit ich Ihre Betrag cha usrächne: "
               "Wie höch isch d Rechnung, weli Franchise händ Si, und wie vill devo isch das Jahr scho "
               "angerechnet? Ich cha Ihne susch au es allgemeins Biispiel zeige.",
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
        "gsw": "Damit ich das cha usrächne: Wie höch isch d Rechnung, und wie vill Franchise isch das Jahr scho "
               "angerechnet? Ich cha Ihne susch au es allgemeins Biispiel zeige.",
        "fr": "Pour pouvoir calculer : quel est le montant de la facture, et combien de franchise avez-vous déjà payé cette année ? "
              "Je peux aussi vous montrer un exemple général.",
        "it": "Per poter calcolare: qual è l'importo della fattura e quanta franchigia ha già pagato quest'anno? "
              "Posso anche mostrarle un esempio generale.",
        "en": "So that I can calculate it: how high is the bill, and how much of the deductible has already been counted "
              "this year? I can also show you a general example.",
    },
}


# Input rule name -> key in _REPLIES (the rules with a fixed question, not an impossible number).
_REPLY_KEY = {"franchise_missing": "franchise_missing", "amounts": "amounts_missing", "bill_missing": "bill_missing"}


def bill_missing_reply(lang: str) -> str:
    """The question for the bill when the Franchise is known (G10-R3 wording), in de/fr/it/en."""
    return _REPLIES["bill_missing"].get(lang, _REPLIES["bill_missing"]["de"])


def swiss_german_reply(check: str | None) -> str | None:
    """The Swiss German question of an input rule (G10-R3..R5) for a Swiss German caller (CSS-61), else None.

    The rules themselves stay language-agnostic; src/answer.py swaps the text when the caller writes Swiss German."""
    key = _REPLY_KEY.get(check or "")
    return _REPLIES[key].get("gsw") if key else None


@dataclass(frozen=True)
class InputCheck:
    rule_id: str  # "G10-R1" .. "G10-R5"
    name: str  # "invalid_franchise" | "contradiction" | "bill_missing" | "franchise_missing" | "amounts"
    lang: str
    matched: tuple[str, ...]
    reply: str
    values: tuple[int | None, int | None] = (None, None)  # CSS-108: the impossible amount and the limit it breaks


def _impossible(text: str, lang: str) -> InputCheck | None:
    """G10-R8: a negative amount ("Rechnung -200", "Franchise von minus 300")."""
    if m := _NEGATIVE.search(text):
        found = _amount_of(m)
        if found and found[0] > 0:
            return InputCheck("G10-R8", "negative_amount", lang, (m.group(0),),
                              impossible_reply("negative_amount", lang, found[0]), (found[0], None))
    return None


def _over_limits(text: str, lang: str) -> InputCheck | None:
    """G10-R6 Selbstbehalt paid above the cap of CHF 700, G10-R7 own share above the bill (CSS-108)."""
    if _SUPPLEMENTARY.search(text):  # supplementary insurance has its own Selbstbehalt (contract)
        return None
    for sentence in _sentences(text):
        if not _PAID.search(sentence):
            continue
        # Certain medicines can produce more than CHF 700 actually paid while
        # a smaller share is counted toward the cap. Keep G10-R6 for ordinary bills.
        if re.search(r"medikament|arzneimittel|medicine|drug|médicament|farmac", text, re.I):
            continue
        for m in _COPAY_AMOUNT.finditer(sentence):
            found = _amount_of(m)
            if found and found[0] > 700 and not _is_year(m, found[1]):
                return InputCheck("G10-R6", "copay_over_cap", lang, (m.group(0),),
                                  impossible_reply("copay_over_cap", lang, found[0]), (found[0], 700))
    bills = []
    for m in _BILL_AMOUNT.finditer(text):
        found = _amount_of(m)
        if found and not _is_year(m, found[1]) and not _NOT_MONEY.match(text, found[1][1]):
            bills.append((found[0], found[1], m))
    if len({a for a, _, _ in bills}) != 1:
        return None
    bill, bill_span, _ = bills[0]
    for m in _SHARE_AMOUNT.finditer(text):
        found = _amount_of(m)
        if not found or found[1] == bill_span or _is_year(m, found[1]) or _NOT_MONEY.match(text, found[1][1]):
            continue
        if found[0] > bill:
            return InputCheck("G10-R7", "share_over_bill", lang, (bills[0][2].group(0), m.group(0)),
                              impossible_reply("share_over_bill", lang, found[0], bill), (found[0], bill))
    return None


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

    `history` (earlier turns) only matters for G10-R4 and G10-R5: a Franchise or amounts the caller gave
    before are not missing (CSS-149)."""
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

    if hit := _impossible(text, lang):
        return hit

    for snippet, value in franchises:
        if value not in VALID:
            reply = impossible_reply("invalid_franchise", lang, value)
            return InputCheck("G10-R1", "invalid_franchise", lang, (snippet,), reply, (value, None))

    if franchises and used_matches:
        franchise = franchises[0][1]
        for m in used_matches:
            if (used := _amount(m.group(1))) > franchise:
                reply = impossible_reply("deductible_over_franchise", lang, used, franchise)
                return InputCheck("G10-R2", "contradiction", lang, (franchises[0][0], m.group(0)), reply,
                                  (used, franchise))

    if hit := _over_limits(text, lang):
        return hit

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
    earlier = " ".join(str(t.get("content") or "") for t in history or () if t.get("role") == "user")
    # CSS-149: a Franchise the caller named in an earlier turn is not missing ("Meine Franchise ist 1500."
    # -> "Und bei einer Rechnung von 3000, was zahle ich?"); the router and the calculator read the history.
    if not franchises and money and asks and (not franchise_word or unknown) and not _franchise_in(earlier):
        return InputCheck(
            "G10-R4", "franchise_missing", lang, tuple(m.group(0) for m in money),
            _REPLIES["franchise_missing"][lang],
        )
    if (not franchises and not money and not used_matches and _BILL.search(text) and not franchise_word_amount(text)
            and (asks or (_ASKS_OWN.search(text) and not _GENERAL.search(text) and not _EXAMPLE.search(text)))
            and not _money_in(earlier)):
        bill = _BILL.search(text)
        return InputCheck("G10-R5", "amounts", lang, (bill.group(0),), _REPLIES["amounts_missing"][lang])
    return None


def _franchise_in(text: str) -> bool:
    """CSS-149: the text names a valid Franchise amount ("Franchise 1500", "Mini Franchise isch 2500")."""
    return any(_amount(m.group(1)) in VALID for m in _FRANCHISE.finditer(text))


def franchise_word_amount(text: str) -> bool:
    """A Franchise word with a spelled-out amount ("Franchise dreihundert"): the caller gave a number."""
    return bool(re.search(r"\b(?:franchise|franchigia|deductible)\w*\s+(?:von\s+|de\s+|di\s+|isch\s+|ist\s+|est\s+|è\s+|is\s+|of\s+)?"
                          r"(?:drei|fünf|tausend|zwei|trois|cinq|mille|deux|tre|cinque|mille|due|three|five|one|two|thousand)",
                          text, re.IGNORECASE))


def _money_in(text: str) -> bool:
    return any(_amount(m.group(1)) >= 20 and not _NOT_MONEY.match(text, m.end()) for m in _ANY_NUM.finditer(text))
