"""Flag transcripts in which the caller reads out or offers personal identifiers.

Flagging only: the transcript is not changed, Stage 2 decides what to say (guardrail G6,
hard rule 4: no personal data accepted or stored).
"""

from __future__ import annotations

import re

_KEYWORDS = re.compile(
    r"versicherten-?\s?nummer|versicherungs-?\s?nummer|kunden-?\s?nummer|policen-?\s?nummer"
    r"|vertrags-?\s?nummer|ahv[- ]?nummer|sozialversicherungsnummer|geburtsdatum|geboren am"
    r"|versichertenkarte|krankenkassenkarte"
    r"|num[ée]ro d['’ ]?assur[ée]|num[ée]ro avs|num[ée]ro de police|date de naissance|carte d['’ ]?assur"
    r"|numero d['’ ]?assicurat|numero avs|data di nascita|tessera d['’ ]?assicura"
    # English (CSS-77)
    r"|insurance (?:number|card)|insured person'?s? number|policy number|customer number|contract number"
    r"|ahv number|social security number|date of birth|born on",
    re.IGNORECASE,
)
# AHV number 756.1234.5678.97 (dots or spaces optional)
_AHV = re.compile(r"\b756[.\s]?\d{4}[.\s]?\d{4}[.\s]?\d{2}\b")
# Long digit sequences (8+ digits, spaces/dots allowed) look like an insurance or policy number
_LONG_ID = re.compile(r"\b\d(?:[.\s]?\d){7,}\b")
# Full dates (12.03.1998, 12. März 1998)
_DATE = re.compile(
    r"\b\d{1,2}\.\s?(?:\d{1,2}\.|januar|februar|märz|april|mai|juni|juli|august|september"
    r"|oktober|november|dezember)\s?(?:19|20)\d{2}\b",
    re.IGNORECASE,
)


_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# A street with a house number. "Arbeitsweg 30 Minuten" or "Arbeitsplatz 2 Jahre" is no address.
_NO_UNIT = r"(?!\s*(?:minute|min\b|stunde|tag|täg|nacht|nächt|woche|monat|jahr|johr|mal\b|km\b|kilomet|franken|chf|fr\b|%|prozent))"
_ADDRESS = re.compile(
    # DE / CH: "Musterstrasse 12", "Basler Strasse 5", "Hörnliweg 3a"
    rf"(?i:\b(?:[a-zäöüéè-]{{3,}}(?:strasse|straße|strass|gasse|gass|weg|platz|allee)|[a-zäöüéè]{{3,}}\s+(?:strasse|straße|strass|gasse))"
    rf"\s+(?!(?:19|20)\d\d\b)\d{{1,3}}[a-z]?\b{_NO_UNIT})"
    # FR "12, rue de la Gare" / "rue de Lausanne 12"; IT "via Roma 12"; EN "12 Main Street"
    r"|\b\d{1,4},?\s+(?:[Rr]ue|[Aa]venue|[Cc]hemin|[Bb]oulevard)\s+(?:de la |de l'|des |du |de |d')?[A-ZÉ][\w'-]+"
    r"|\b(?:[Rr]ue|[Aa]venue|[Cc]hemin|[Bb]oulevard)\s+(?:de la |de l'|des |du |de |d')?[A-ZÉ][\w'-]+\s+\d{1,4}\b"
    r"|\b[Vv]ia\s+[A-Z]\w+(?:\s+[A-Z]\w+)?\s+\d{1,4}\b"
    r"|\b\d{1,4}\s+[A-Z]\w+\s+(?:Street|Road|Avenue|Lane)\b"
)
# "Rechnung 1000 Franken, vom 3. März 2026": the date of a treatment or a bill, not a birth date. Only a
# recent year, only next to such a word and never with a birth word anywhere in the text.
_BILL_CONTEXT = re.compile(r"rechnung|rächnig|behandlung|arztbesuch|beim (?:arzt|dokter)|spital|facture|consultation|fattura|visita|\bbill\b|invoice", re.IGNORECASE)
_BIRTH_CONTEXT = re.compile(r"gebor|geburt|jahrgang|\bné\b|\bnée\b|naissance|\bnat[oa]\b|nascita|born|birth", re.IGNORECASE)
_RECENT_YEAR = re.compile(r"(?:2025|2026|2027)$")


def _without_treatment_dates(text: str) -> str:
    """The text without recent dates that belong to a bill or a treatment; unchanged otherwise."""
    if not _BILL_CONTEXT.search(text) or _BIRTH_CONTEXT.search(text):
        return text
    return _DATE.sub(lambda m: " " if _RECENT_YEAR.search(m.group(0)) else m.group(0), text)


def detect_personal_data(text: str) -> bool:
    rest = _without_treatment_dates(text)
    return bool(_KEYWORDS.search(text) or _AHV.search(text) or _EMAIL.search(text) or _ADDRESS.search(text)
                or _LONG_ID.search(rest) or _DATE.search(rest))
