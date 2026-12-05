"""Turn a checked answer text into text the TTS model can read aloud (CSS-70).

The TTS model reads digits badly ("CHF 2'500" becomes a string of single digits), so every amount,
percentage, year and date is written out in words first, per language (num2words: de, fr, it, en).
Markdown and links are removed: the source link stays on screen and is not read aloud.

This changes only how the answer is written, never what it says: the same numbers, in words.
"""

from __future__ import annotations

import re

from num2words import num2words

LANGS = ("de", "fr", "it", "en")
# French as spoken in Switzerland: septante, huitante, nonante (the STT reads both forms).
_N2W_LANG = {"de": "de", "fr": "fr_CH", "it": "it", "en": "en"}

_CURRENCY = {"de": ("Franken", "Franken"), "fr": ("franc", "francs"), "it": ("franco", "franchi"),
             "en": ("franc", "francs")}
_CENTS_JOIN = {"de": " ", "fr": " ", "it": " e ", "en": " and "}
_PERCENT = {"de": "Prozent", "fr": "pour cent", "it": "per cento", "en": "percent"}
_RANGE = {"de": " bis ", "fr": " à ", "it": " a ", "en": " to "}
_MONTHS = {
    "de": ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September",
           "Oktober", "November", "Dezember"],
    "fr": ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
           "octobre", "novembre", "décembre"],
    "it": ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
           "settembre", "ottobre", "novembre", "dicembre"],
    "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September",
           "October", "November", "December"],
}
_ABBREVIATIONS = {
    "de": {"z.B.": "zum Beispiel", "z. B.": "zum Beispiel", "bzw.": "beziehungsweise",
           "d.h.": "das heisst", "d. h.": "das heisst", "ca.": "circa", "inkl.": "inklusive",
           "usw.": "und so weiter", "evtl.": "eventuell", "max.": "maximal", "min.": "mindestens",
           "Nr.": "Nummer", "u.a.": "unter anderem", "resp.": "respektive", "ggf.": "gegebenenfalls"},
    "fr": {"p. ex.": "par exemple", "p.ex.": "par exemple", "env.": "environ", "max.": "maximum",
           "min.": "minimum", "etc.": "et cetera", "n°": "numéro"},
    "it": {"ad es.": "ad esempio", "ecc.": "eccetera", "ca.": "circa", "max.": "massimo",
           "min.": "minimo", "n.": "numero"},
    "en": {"e.g.": "for example", "i.e.": "that is", "approx.": "approximately", "max.": "maximum",
           "min.": "minimum", "incl.": "including", "etc.": "et cetera", "no.": "number"},
}

# How the voice should say words it reads the English way (CSS-70). Only the spoken text changes; the
# answer on screen keeps the real spelling. Matches inside compounds too ("Wahlfranchise").
_PRONUNCIATION = {
    "de": {"Franchise": "Franschiese"},
    "fr": {},
    "it": {},
    "en": {},
}

# A number as answers write it: 2'500 / 2’500 / 2 500 / 2.500 (thousands), 1'234.50, 10, 0,5.
_NUM = r"\d{1,3}(?:['’   ]\d{3})+(?:[.,]\d{1,2})?|\d{1,3}(?:\.\d{3})+(?![.,]?\d)|\d+(?:[.,]\d+)?"
_CUR_BEFORE = re.compile(rf"\b(?:CHF|SFr\.?|Fr\.)\s*({_NUM})(?:\.[-–—]{{1,2}})?", re.IGNORECASE)
_CUR_AFTER = re.compile(
    rf"({_NUM})(?:\.[-–—]{{1,2}})?\s*(?:CHF|Franken|Fr\.|francs?|franchi|franco)(?![a-zäöüéèà])",
    re.IGNORECASE,
)
_PERCENT_RE = re.compile(rf"({_NUM})\s*(?:%|Prozent|pour\s*cent|per\s*cento)", re.IGNORECASE)
_RANGE_RE = re.compile(rf"({_NUM})\s*[–—-]\s*(?=\d)")
_DATE_RE = re.compile(r"\b(\d{1,2})\.\s?(\d{1,2})\.\s?((?:19|20)\d{2})\b")
_YEAR_RE = re.compile(r"\b((?:19|20)\d{2})\b")
_NUMBER_RE = re.compile(rf"(?<![\w])({_NUM})(?![\w])")
_BARE_CHF = re.compile(r"\bCHF\b")

_PHONE = re.compile(r"(?<![\w'’])(?:\+41\s?|0)\d{2,3}(?:\s\d{2,3}){2,3}(?![\w'’])")
_ROUND_THE_CLOCK = {"de": "rund um die Uhr", "fr": "vingt-quatre heures sur vingt-quatre",
                    "it": "ventiquattro ore su ventiquattro", "en": "around the clock"}
# English answers write thousands with a comma ("CHF 2,500", CSS-77); read as 2'500 before anything else.
_EN_THOUSANDS = re.compile(r"\b\d{1,3}(?:,\d{3})+(?!\d|,\d)")

_DOMAIN = re.compile(r"\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:ch|com|org|net|swiss|eu)\b", re.IGNORECASE)
_DOT = {"de": " Punkt ", "fr": " point ", "it": " punto ", "en": " dot "}

_MD_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_URL = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_MD_MARKS = re.compile(r"\*\*|__|`+|^#{1,6}\s*|^>\s?", re.MULTILINE)
_BULLET = re.compile(r"^\s*(?:[-•*–]|\d+[.)])\s+", re.MULTILINE)


def base_language(lang: str | None) -> str:
    """'de-CH-VS', 'gsw', 'fr-CH', 'it', 'en' -> 'de' | 'fr' | 'it' | 'en'. Anything else is read in German."""
    code = (lang or "de").split("-")[0].lower()
    return code if code in LANGS else "de"


def _value(raw: str) -> tuple[int, int | None]:
    """'2'500' -> (2500, None), '1'234.50' -> (1234, 50), '0,5' -> (0, 5), '1.000' -> (1000, None)."""
    s = re.sub(r"['’   ]", "", raw)
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", s):  # 1.000 written with a dot as thousands separator
        return int(s.replace(".", "")), None
    m = re.fullmatch(r"(\d+)(?:[.,](\d+))?", s)
    if not m:
        return 0, None
    whole, frac = m.groups()
    if frac is None or int(frac) == 0:
        return int(whole), None
    return int(whole), int(frac.ljust(2, "0")) if len(frac) <= 2 else int(frac)


def _words(n: int, lang: str) -> str:
    text = num2words(n, lang=_N2W_LANG[lang])
    if lang == "de":
        text = text.replace("ß", "ss")  # Swiss spelling
        text = re.sub(r"^eintausend", "tausend", text)
        text = re.sub(r"^einhundert", "hundert", text)
    elif lang == "en":
        text = text.replace(",", "")  # "two thousand, five hundred" reads as two phrases
    return text


def _decimal(raw: str, lang: str) -> str:
    whole, frac = _value(raw)
    if frac is None:
        return _words(whole, lang)
    comma = {"de": "Komma", "fr": "virgule", "it": "virgola", "en": "point"}[lang]
    digits = re.split(r"[.,]", re.sub(r"['’   ]", "", raw))[-1]
    return f"{_words(whole, lang)} {comma} {' '.join(_words(int(d), lang) for d in digits)}"


def _amount(raw: str, lang: str) -> str:
    whole, cents = _value(raw)
    one, many = _CURRENCY[lang]
    unit = one if whole == 1 and lang != "de" else many
    if lang == "de" and whole == 1:
        spoken = "ein"
    elif lang == "it" and whole == 1:
        spoken = "un"
    else:
        spoken = _words(whole, lang)
    text = f"{spoken} {unit}"
    if cents:
        text += _CENTS_JOIN[lang] + _words(cents, lang)
    return text


def _date(m: re.Match, lang: str) -> str:
    day, month, year = int(m[1]), int(m[2]), int(m[3])
    if not (1 <= day <= 31 and 1 <= month <= 12):
        return m[0]
    year_words = _year(year, lang)
    month_name = _MONTHS[lang][month - 1]
    if lang == "de":
        # "ersten Januar": the form after am / ab / vom / bis zum, the usual way a date is read.
        return f"{num2words(day, lang='de', to='ordinal')}n {month_name} {year_words}".replace("ß", "ss")
    if lang == "fr":
        return f"{'premier' if day == 1 else _words(day, lang)} {month_name} {year_words}"
    if lang == "en":
        return f"{num2words(day, lang='en', to='ordinal')} of {month_name} {year_words}"
    return f"{'primo' if day == 1 else _words(day, lang)} {month_name} {year_words}"


def _year(year: int, lang: str) -> str:
    if lang == "de":
        return num2words(year, lang="de", to="year").replace("ß", "ss")
    if lang == "en":
        return num2words(year, lang="en", to="year")
    return _words(year, lang)


def _phone(raw: str, lang: str) -> str:
    """'0844 277 277' -> digit by digit, a pause between the groups."""
    plus = {"de": "plus", "fr": "plus", "it": "più", "en": "plus"}[lang]
    groups = raw.replace("+", f"{plus} ").split()
    return ", ".join(g if g == plus else " ".join(_words(int(d), lang) for d in g) for g in groups)


def clean_text(text: str) -> str:
    """Remove markdown, links and list markers; keep the words."""
    text = _MD_LINK.sub(r"\1", text)
    text = _URL.sub("", text)
    text = _MD_MARKS.sub("", text)
    text = _BULLET.sub("", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\s*\n\s*", "\n", text)
    text = re.sub(r"\(\s*\)", "", text)
    return text.strip()


def normalize(text: str, lang: str | None = "de") -> str:
    """Speakable text: amounts, percentages, dates, years and other numbers as words."""
    lang = base_language(lang)
    text = clean_text(text)
    if lang == "en":
        text = _EN_THOUSANDS.sub(lambda m: m[0].replace(",", "'"), text)
    for short, long in sorted(_ABBREVIATIONS[lang].items(), key=lambda kv: -len(kv[0])):
        text = re.sub(rf"(?<![\w]){re.escape(short)}", long, text)
    # A web address the caller should type: read "priminfo.admin.ch" as "priminfo Punkt admin Punkt C H".
    text = _DOMAIN.sub(lambda m: _DOT[lang].join(
        " ".join(p.upper()) if p.lower() in {"ch", "eu"} else p for p in m[0].split(".")), text)
    text = _PHONE.sub(lambda m: _phone(m[0], lang), text)
    text = re.sub(r"\b24\s?/\s?7\b", _ROUND_THE_CLOCK[lang], text)
    text = _RANGE_RE.sub(lambda m: m[1] + _RANGE[lang], text)
    text = _CUR_BEFORE.sub(lambda m: _amount(m[1], lang), text)
    text = _CUR_AFTER.sub(lambda m: _amount(m[1], lang), text)
    text = _PERCENT_RE.sub(lambda m: f"{_decimal(m[1], lang)} {_PERCENT[lang]}", text)
    text = _DATE_RE.sub(lambda m: _date(m, lang), text)
    text = _YEAR_RE.sub(lambda m: _year(int(m[1]), lang), text)
    text = _NUMBER_RE.sub(lambda m: _decimal(m[1], lang), text)
    text = _BARE_CHF.sub(_CURRENCY[lang][1], text)
    for word, spoken in _PRONUNCIATION[lang].items():
        text = re.sub(word, lambda m: spoken if m[0][0].isupper() else spoken.lower(), text, flags=re.IGNORECASE)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


_SENTENCE_END = re.compile(r"(?<=[.!?…:;])\s+|\n+")


def split_sentences(text: str, min_chars: int = 40, max_chars: int = 300) -> list[str]:
    """Chunks to synthesise one after the other, so the first one plays while the rest is made.

    Very short sentences are joined to the next one; very long ones are cut at a comma.
    """
    parts = [p.strip() for p in _SENTENCE_END.split(text) if p and p.strip()]
    chunks: list[str] = []
    for part in parts:
        while len(part) > max_chars:
            cut = part.rfind(", ", 0, max_chars)
            cut = cut + 1 if cut > min_chars else part.rfind(" ", 0, max_chars)
            if cut <= 0:
                break
            chunks.append(part[:cut].strip())
            part = part[cut:].strip()
        if chunks and len(chunks[-1]) < min_chars and len(chunks[-1]) + len(part) < max_chars:
            chunks[-1] = f"{chunks[-1]} {part}"
        else:
            chunks.append(part)
    return chunks
