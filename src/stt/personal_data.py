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


def detect_personal_data(text: str) -> bool:
    return bool(_KEYWORDS.search(text) or _AHV.search(text) or _LONG_ID.search(text) or _DATE.search(text))
