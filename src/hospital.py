"""Hospital stay in the caller's words (CSS-87): chargeable days and why no contribution is due.

Rules only, no model: the days decide an amount (CHF 15 per day, KVV Art. 104), so they come from
the caller's own words, never from Apertus (G4). The calculator adds the contribution.

- "5 Tage im Spital" counts the days of the stay; the exit day is free (KVV Art. 104 para. 1bis),
  so 5 days are 4 chargeable days. "4 Nächte" are 4 chargeable days.
- A number of days without a hospital word ("3 Tage krank") is no hospital stay.
- Exempt (KVV Art. 104 para. 2): children (the calculator's `is_child`), young adults up to 25 in
  education ("ausbildung"), maternity ("mutterschaft").
"""

from __future__ import annotations

import re
from collections.abc import Iterable

_HOSPITAL = re.compile(
    r"spital|spitau|spittel|krankenhaus|klinik|station[äa]r|hospitali|hôpital|hopital|clinique"
    r"|ospedal|clinica|ricover|degenz|hospital",
    re.IGNORECASE,
)
_NUMBER_WORDS = {
    # DE / Swiss German
    "ein": 1, "einen": 1, "eine": 1, "einem": 1, "ei": 1, "eis": 1, "zwei": 2, "zwöi": 2, "zwee": 2, "drei": 3,
    "drü": 3, "vier": 4, "vieri": 4, "fünf": 5, "füf": 5, "foif": 5, "sechs": 6, "sächs": 6,
    "sieben": 7, "sibe": 7, "acht": 8, "achti": 8, "neun": 9, "nün": 9, "zehn": 10, "zäh": 10, "zäni": 10,
    "elf": 11, "zwölf": 12, "zwöuf": 12, "vierzehn": 14,
    # FR
    "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8,
    "neuf": 9, "dix": 10, "douze": 12, "quatorze": 14,
    # IT
    "uno": 1, "una": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sei": 6, "sette": 7, "otto": 8,
    "nove": 9, "dieci": 10, "dodici": 12, "quattordici": 14,
    # EN
    "one": 1, "a": 1, "two": 2, "three": 3, "four": 4, "five": 5, "seven": 7, "eight": 8, "nine": 9,
    "ten": 10, "twelve": 12, "fourteen": 14,
}
_NUM = r"\b(\d{1,3}|" + "|".join(sorted(map(re.escape, _NUMBER_WORDS), key=len, reverse=True)) + r")"
_NIGHTS = re.compile(_NUM + r"\s+(?:nächte|nacht|nächt|nuits?|notti|notte|nights?)\b", re.IGNORECASE)
_DAYS = re.compile(_NUM + r"\s+(?:tage[ns]?|tag|täg|tög|jours?|journées?|giorni|giorno|days?)\b", re.IGNORECASE)
# "3 Tage" is a stay only together with a hospital word somewhere in the same turn.

_EDUCATION = re.compile(
    r"in\s+(?:der\s+)?ausbildung|ausbildig|\blehre\b|\blehr\b|lehrling|lernende|stift\b|studier|studiere|studium|student"
    r"|gymi\b|gymnasium|en\s+formation|apprenti|étudiant|etudiant|j'étudie|j'etudie|aux études"
    r"|in\s+formazione|apprendista|studente|studentessa|studio\s+all|university|in\s+education|apprentice"
    r"|i\s+study|i'm\s+studying|college",
    re.IGNORECASE,
)
_AGE = re.compile(
    r"\b(?:ich\s+bin|i\s+bi|bin|j'ai|ho|i\s+am|i'm|im)\s+(\d{2})\b(?!\s*(?:franken|franke|francs?|chf|fr\.|%|tage|jours|giorni|days))"
    r"|\b(\d{2})[- ]?(?:jährig|järig|jahre\s+alt|jahre|ans|anni|years?[- ]old)\b",
    re.IGNORECASE,
)
_MATERNITY = re.compile(
    r"geburt|entbindung|niederkunft|schwanger|mutterschaft|accouchement|naissance|enceinte|grossesse|maternité"
    r"|parto|gravidanza|incinta|maternità|childbirth|gave birth|giving birth|pregnan|maternity",
    re.IGNORECASE,
)


def _number(word: str) -> int:
    return int(word) if word.isdigit() else _NUMBER_WORDS[word.lower()]


def hospital_days(text: str) -> int | None:
    """Chargeable hospital days the caller names in `text`, or None when no hospital stay is named.

    Nights count as they are; days of the stay count without the exit day (at least 0).
    """
    if not _HOSPITAL.search(text):
        return None
    if m := _NIGHTS.search(text):
        return _number(m.group(1))
    if m := _DAYS.search(text):
        return max(_number(m.group(1)) - 1, 0)
    return None


def hospital_exempt(turns: Iterable[str]) -> str | None:
    """Why no hospital contribution is due, from the caller's own turns: "ausbildung", "mutterschaft"
    or None. Children are the calculator's `is_child`. In education counts only up to 25 (an age
    over 25 said in the same words cancels it)."""
    text = " ".join(turns)
    if _MATERNITY.search(text):
        return "mutterschaft"
    if _EDUCATION.search(text):
        ages = [int(a) for m in _AGE.finditer(text) for a in m.groups() if a]
        if not ages or ages[-1] <= 25:
            return "ausbildung"
    return None


__all__ = ["hospital_days", "hospital_exempt"]
