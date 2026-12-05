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
_NIGHTS = re.compile(_NUM + r"\s+(?:nächten|nächte|nacht|nächt|nuits?|notti|notte|nights?)\b", re.IGNORECASE)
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


# A24 (CSS-87): "Ich war 3 Tage im Spital, was zahle ich?" names the stay but no bill. The bot cannot
# compute the whole amount, but it can answer: the rule (Franchise, 10 % Selbstbehalt, cap 700, the BAG
# cost sharing page) and the hospital contribution for the days the caller said (KVV Art. 104),
# then ask for the bill. Numbers in the text: only the law's and the calculator's (CHF 15 x days).
_NO_BILL = {
    "de": "Bei einem Spitalaufenthalt zahlen Sie wie bei jeder Rechnung zuerst Ihre Franchise und danach 10 % "
          "Selbstbehalt, höchstens CHF 700 im Jahr. Dazu kommt der Spitalbeitrag von CHF 15 pro Tag; der "
          "Austrittstag zählt nicht. Für Ihren Aufenthalt sind das {days} Tage, also CHF {amount}. Wenn Sie mir "
          "die Höhe der Spitalrechnung und Ihre Franchise sagen, rechne ich Ihnen den ganzen Betrag aus.",
    "gsw": "Bimne Spitalufenthalt zahled Si wie bi jeder Rechnung zersch Ihri Franchise und dänn 10 % "
           "Selbstbehalt, höchstens CHF 700 im Jahr. Dezue chunnt de Spitalbiitrag vo CHF 15 pro Tag; de "
           "Ustrittstag zellt nöd. Für Ihre Ufenthalt sind das {days} Täg, also CHF {amount}. Wänn Si mir "
           "säged, wie höch d Spitalrechnung isch und weli Franchise Si händ, rächne ich Ihne de ganz Betrag us.",
    "fr": "Pour un séjour à l'hôpital, vous payez comme pour toute facture d'abord votre franchise, puis 10 % "
          "de quote-part, au maximum CHF 700 par année. S'y ajoute la contribution aux frais de séjour "
          "hospitalier de CHF 15 par jour ; le jour de sortie ne compte pas. Pour votre séjour, cela fait {days} "
          "jours, donc CHF {amount}. Si vous me donnez le montant de la facture de l'hôpital et votre franchise, "
          "je calcule le montant total.",
    "it": "Per una degenza in ospedale paga, come per ogni fattura, prima la sua franchigia e poi il 10 % di "
          "aliquota percentuale, al massimo CHF 700 all'anno. In più c'è il contributo ai costi di degenza "
          "ospedaliera di CHF 15 al giorno; il giorno d'uscita non conta. Per la sua degenza sono {days} giorni, "
          "quindi CHF {amount}. Se mi dice l'importo della fattura dell'ospedale e la sua franchigia, le calcolo "
          "l'importo totale.",
    "en": "For a hospital stay you pay, as for any bill, first your deductible (Franchise) and then 10 % "
          "co-payment (Selbstbehalt), at most CHF 700 a year. On top comes the hospital contribution of CHF 15 "
          "a day; the day you leave does not count. For your stay that is {days} days, so CHF {amount}. If you "
          "tell me the amount of the hospital bill and your deductible, I will work out the whole amount.",
}
# CSS-178: the BAG cost sharing page of the caller's language states every rule of the reply (Franchise, 10 %,
# CHF 700, CHF 15 per day); the Priminfo FAQ cited before has no hospital contribution. KVV Art. 104 (German only,
# no FR/IT law page yet) stays for the exit day. English cites the German pages (CSS-77).
_NO_BILL_SOURCES = {
    "de": ("bag-kostenbeteiligung", "law-kvv-art-93-103-104"),
    "fr": ("bag-fr-participation-aux-couts", "law-kvv-art-93-103-104"),
    "it": ("bag-it-partecipazione-costi", "law-kvv-art-93-103-104"),
    "en": ("bag-kostenbeteiligung", "law-kvv-art-93-103-104"),
}
HOSPITAL_DAY_FEE = 15  # CHF per chargeable day, KVV Art. 104 para. 1 (src/calculator.py uses the same)


def stay_without_bill(text: str) -> int | None:
    """Chargeable days when `text` names a hospital stay and no other number (no bill, no Franchise), else None."""
    days = hospital_days(text)
    if days is None or days == 0:
        return None
    rest = _NIGHTS.sub(" ", text) if _NIGHTS.search(text) else _DAYS.sub(" ", text, count=1)
    return None if re.search(r"\d", rest) else days


def no_bill_reply(days: int, lang: str, dialect: bool = False) -> tuple[str, tuple[str, ...], dict]:
    """(text, source ids, calculator-like output) for a stay without a bill. The output carries the
    contribution so the number check (C-NUM, G4) sees where CHF 15 x days comes from."""
    lang = lang if lang in _NO_BILL else "de"
    key = "gsw" if dialect and lang == "de" else lang
    amount = days * HOSPITAL_DAY_FEE
    text = _NO_BILL[key].format(days=days, amount=amount)
    output = {"hospital_days": days, "hospital_day_fee": f"{HOSPITAL_DAY_FEE}.00",
              "hospital_contribution": f"{amount}.00"}
    return text, _NO_BILL_SOURCES[lang], output


__all__ = ["HOSPITAL_DAY_FEE", "hospital_days", "hospital_exempt", "no_bill_reply", "stay_without_bill"]
