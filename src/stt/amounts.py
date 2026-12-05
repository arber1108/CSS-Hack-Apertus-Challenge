"""Find CHF amounts in a transcript, as numbers, in the order spoken.

The Swiss German model sometimes writes digits ("1'000 Franken") and sometimes words
("dreihundert Franken"), so both are handled, in German, Swiss German, French and Italian.
This is extraction only; Stage 2 confirms the amounts before the calculator uses them.
"""

from __future__ import annotations

import re
from functools import lru_cache

# Number morphemes. Multipliers are 100 and 1000; "und"/"et"/"e" join parts and carry no value.
_WORDS: dict[str, int | None] = {
    # German
    "ein": 1, "eins": 1, "eine": 1, "einen": 1, "zwei": 2, "zwo": 2, "drei": 3, "vier": 4,
    "fünf": 5, "fuenf": 5, "sechs": 6, "sech": 6, "sieben": 7, "sieb": 7, "acht": 8, "neun": 9,
    "zehn": 10, "elf": 11, "zwölf": 12, "zwoelf": 12, "zwanzig": 20, "dreissig": 30,
    "dreißig": 30, "vierzig": 40, "fünfzig": 50, "sechzig": 60, "siebzig": 70, "achtzig": 80,
    "neunzig": 90, "hundert": 100, "tausend": 1000, "und": None,
    # Swiss German spellings
    "eis": 1, "zwöi": 2, "zwee": 2, "drü": 3, "drüü": 3, "füf": 5, "föif": 5, "sächs": 6,
    "sibe": 7, "nün": 9, "nüün": 9, "zäh": 10, "zwänzg": 20, "drissg": 30, "füfzg": 50,
    "hunderd": 100, "hundertt": 100, "tuusig": 1000, "tausig": 1000, "tusig": 1000,
    # French
    "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7,
    "huit": 8, "neuf": 9, "dix": 10, "onze": 11, "douze": 12, "treize": 13, "quatorze": 14,
    "quinze": 15, "seize": 16, "vingt": 20, "vingts": 20, "trente": 30, "quarante": 40,
    "cinquante": 50, "soixante": 60, "septante": 70, "huitante": 80, "octante": 80,
    "nonante": 90, "quatre-vingt": 80, "quatre-vingts": 80, "cent": 100, "cents": 100,
    "mille": 1000, "et": None,
    # Italian
    "uno": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sette": 7, "otto": 8,
    "nove": 9, "dieci": 10, "venti": 20, "trenta": 30, "quaranta": 40, "cinquanta": 50,
    "cento": 100, "mila": 1000, "sei": 6, "undici": 11, "dodici": 12, "tredici": 13,
    "quattordici": 14, "quindici": 15, "sedici": 16, "diciassette": 17, "diciotto": 18,
    "diciannove": 19, "sessanta": 60, "settanta": 70, "ottanta": 80, "novanta": 90,
    # English (CSS-77); "one" stays out: "the one with" is no amount
    "two": 2, "three": 3, "four": 4, "five": 5, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100, "thousand": 1000, "and": None,
}
_MAX_LEN = max(map(len, _WORDS))

_CURRENCY = {"franken", "franke", "fr", "chf", "francs", "franc", "franchi", "franco",
             "stutz", "fränkli", "sfr"}
_PERCENT = {"%", "prozent", "pour", "pourcent", "percento", "per", "percent"}
_MONEY_NOUNS = ("franchise", "rechnung", "rächnig", "rechnig", "betrag", "kosten", "selbstbehalt", "prämie",
                "facture", "montant", "quote-part", "fattura", "importo", "deductible", "bill", "amount", "invoice")

_TOKEN = re.compile(
    r"\d{1,3}(?:,\d{3})+(?!\d|,\d)(?:\.\d{1,2})?"  # English 2,500 / 1,000.50 (CSS-77)
    r"|\d{1,3}(?:['’ .]\d{3})+(?:[.,]\d{1,2})?"  # 1'000 / 1 000 / 1.000(,50)
    r"|\d+(?:[.,]\d{1,2})?"
    r"|[a-zäöüßéèàâêîôûç]+(?:-[a-zäöüßéèàâêîôûç]+)*"
    r"|%|\S"
)


@lru_cache(maxsize=4096)
def _segment(word: str) -> tuple[int | None, ...] | None:
    """Split a (compound) number word into morpheme values, or None if it is not one."""
    if word in _WORDS:
        return (_WORDS[word],)
    if "-" in word:
        parts = [_segment(p) for p in word.split("-")]
        return None if any(p is None for p in parts) else tuple(v for p in parts for v in p)
    for n in range(min(_MAX_LEN, len(word)), 1, -1):
        head = word[:n]
        if head in _WORDS:
            rest = _segment(word[n:])
            if rest is not None:
                return (_WORDS[head], *rest)
    return None


def _word_values(token: str) -> tuple[int | None, ...] | None:
    vals = _segment(token)
    if vals is None or all(v is None for v in vals):
        return None
    return vals


def _digit_value(token: str) -> float | None:
    if not token[0].isdigit():
        return None
    t = re.sub(r"['’ ]", "", token)
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?", t):  # English 2,500
        return float(t.replace(",", ""))
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?", t):  # 1.000,50
        t = t.replace(".", "").replace(",", ".")
    return float(t.replace(",", "."))


def _compose(values: list[float]) -> float:
    total, current = 0.0, 0.0
    for v in values:
        if v == 100:
            current = (current or 1) * 100
        elif v == 1000:
            total += (current or 1) * 1000
            current = 0
        else:
            current += v
    return total + current


def extract_amounts(text: str) -> list[float | int]:
    tokens = _TOKEN.findall(text.lower())
    amounts: list[float | int] = []
    i = 0
    while i < len(tokens):
        start, values, digits = i, [], False
        while i < len(tokens):
            tok = tokens[i]
            d = _digit_value(tok)
            w = None if d is not None else _word_values(tok)
            if d is not None:
                if values:  # a written number stands alone: "300 2500" or "300 und 2'500" are two amounts
                    break
                values.append(d)
                digits = True
            elif w is not None:
                if digits:
                    break
                values.extend(v for v in w if v is not None)
            elif tok in ("und", "et", "e", "and") and values and not digits and i + 1 < len(tokens) and (
                _word_values(tokens[i + 1])
            ):
                pass
            else:
                break
            i += 1
        if not values:
            i += 1
            continue
        value = _compose(values)
        nxt = tokens[i] if i < len(tokens) else ""
        prev = [t for t in tokens[max(0, start - 2):start] if t != "."]
        before = tokens[max(0, start - 5):start]
        is_digit_span = all(_digit_value(t) is not None for t in tokens[start:i])
        if nxt in _PERCENT:
            continue
        if nxt in _CURRENCY or (prev and prev[-1] in _CURRENCY):
            pass
        elif any(t.startswith(_MONEY_NOUNS) or t.endswith("rechnung") for t in before) and (
            is_digit_span or value >= 20  # "Franchise ist dreihundert": words without "Franken" (STT, 4 Dec)
        ):
            if 1900 <= value <= 2100 and value == int(value):  # probably a year
                continue
        else:
            continue
        amounts.append(int(value) if value == int(value) else value)
    return amounts
