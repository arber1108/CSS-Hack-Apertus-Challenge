"""Output allowlist (CSS-119): what an answer may contain when it leaves the server.

The other post-checks look for things that are wrong (a recommendation, an invented amount). This
module is the opposite: a short list of what is allowed, and everything else is refused. It is used by
the check C-ALLOW in src/guardrails.py, which runs on every answer like the other checks (one
regeneration, then the fixed template).

Allowed:
- routes: the five behaviours and the stage-2 routes that map onto them (guardrails.md section 2);
- phone numbers: the numbers written in the contact sources (CSS contact pages and the 144 pages of
  ch.ch), plus the numbers in the sources the answer cites; short numbers such as 144 are not checked
  here (they look like amounts and C-NUM covers amounts);
- links: hosts of the knowledge index URLs plus the CSS contact hosts, written as a bare host or with
  https://, and hosts written in a cited source (CSS-164, cantonal IPV offices); never http://,
  javascript:, data: or vbscript:;
- e-mail addresses: only those written in a cited source;
- street addresses and PO boxes: only those written in a cited source, word for word (CSS-164, CSS-173);
- no HTML tags in any text field;
- every cited source URL is the URL of that source in the index.

Nothing is typed twice: the numbers and hosts are read from src/knowledge/ (cached once per process).
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from functools import lru_cache
from urllib.parse import urlparse

from src.certainty import INDEX_FILE
from src.knowledge_base import load_sources

# Five behaviours (guardrails.md section 2) and the stage-2 routes that map onto them (behaviour_of()).
BEHAVIOURS = frozenset({"answer", "clarify", "no_recommendation", "handover", "medical_referral"})
STAGE2_ROUTES = frozenset({
    "explain", "calculate", "recommendation_redirect", "decline", "personal_data_handover",
    "out_of_scope_handover", "emergency", "smalltalk",
})
ALLOWED_ROUTES = BEHAVIOURS | STAGE2_ROUTES

# Sources whose phone numbers are always allowed: the CSS contact pages and the emergency pages.
CONTACT_SOURCE_IDS = frozenset({
    "css-kontakt-medizinischer-rat", "css-fr-contact", "css-it-contatto",
    "notfall-144", "notfall-fr-144", "notfall-it-144",
})
# Hosts the fixed replies name without a source URL (myCSS app on my.css.ch, the CSS website), and
# priminfo.ch: the BAG names it "der einzig offizielle Prämienrechner des BAG" and links www.priminfo.ch
# (bag.admin.ch, "Vorsicht bei Prämienrechnern: priminfo.ch nutzen"); the 70B writes it instead of priminfo.admin.ch.
EXTRA_HOSTS = frozenset({"css.ch", "my.css.ch", "priminfo.ch"})

# A phone number: Swiss (+41 / 0041 / 0, then 8 or 9 more digits in groups: 058 277 77 77, 0844 277 277)
# or any other international number (+49 30 ..., 0049 ...).
PHONE_RE = re.compile(
    r"(?<![\d'’.,])(?:(?:\+|00)\s?\d{1,3}|0)\s?\(?0?\)?\s?\d{2,4}(?:[ .\-/\u00a0\u202f]?\d{2,4}){1,4}(?![\d'’])"
)
_URL_RE = re.compile(r"\b(?:https?|ftp)://[^\s<>\"')\]]+", re.I)
_BAD_SCHEME_RE = re.compile(r"\b(?:javascript|vbscript)\s*:|\bdata:\s*[a-z]+/[\w.+-]+|\bfile://", re.I)
_TLDS = "ch|com|org|net|io|de|fr|it|at|li|eu|info|biz|app|co|me|ly|xyz|ru|cn|swiss|online|site|link|top|click"
_HOST_RE = re.compile(rf"(?<![@\w.-])(?:www\.)?(?:[a-z0-9-]+\.)+(?:{_TLDS})\b(?![\w-])", re.I)
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_TAG_RE = re.compile(r"<\s*/?\s*[a-z!][^>]*>", re.I)
# A street address (CSS-164: the 70B gave the Vaud office the street of the Neuchâtel office).
_STREET_RE = re.compile(
    r"\b[\wäöüéèàâ'’-]{2,}(?:strasse|str\.|gasse|weg|platz|steig)\s+\d+[a-z]?\b"
    r"|\b(?:rue|route|rte|avenue|av\.|chemin|impasse|viale|piazza)\s+(?:[\wäöüéèàâ'’-]+\s+){1,4}\d+[a-z]?\b"
    # CSS-173: a PO box the canton list does not give ("Postfach, 4058 Basel").
    r"|\b(?:postfach|case postale|casella postale|po box|p\.o\. box)\b(?:\s+\d+)?",
    re.I,
)

# Fields that are not text the caller sees (or are checked on their own).
_SKIP_KEYS = frozenset({"checks", "failed_attempts", "sources", "route", "language", "guardrails_triggered",
                        "not_sure_reasons"})


def normalise_phone(raw: str) -> str:
    """Swiss numbers as digits with a leading 0 ('+41 58 277 77 77' -> '0582777777'); other countries as
    '+' and digits ('+49 30 1234 5678' -> '+493012345678')."""
    digits = re.sub(r"\D", "", raw.replace("(0)", ""))
    international = raw.strip().startswith("+") or digits.startswith("00")
    digits = digits[2:] if digits.startswith("00") else digits
    if international:
        return "0" + digits[2:] if digits.startswith("41") else "+" + digits
    return digits


def is_phone(number: str) -> bool:
    """A real phone number, not an amount or a date: 9 to 11 Swiss digits, or 8 to 15 international ones."""
    if number.startswith("+"):
        return 8 <= len(number) - 1 <= 15
    return number.startswith("0") and 9 <= len(number) <= 11


def phones_in(text: str) -> set[str]:
    return {n for n in map(normalise_phone, PHONE_RE.findall(text or "")) if is_phone(n)}


def _host(url_or_host: str) -> str:
    host = urlparse(url_or_host).hostname if "://" in url_or_host else url_or_host.split("/")[0]
    host = (host or "").lower().rstrip(".")
    return host[4:] if host.startswith("www.") else host


@lru_cache(maxsize=1)
def _index() -> dict[str, dict]:
    return {e["id"]: e for e in json.loads(INDEX_FILE.read_text(encoding="utf-8"))}


@lru_cache(maxsize=1)
def _texts() -> dict[str, str]:
    return {s.id: s.text for s in load_sources()}


@lru_cache(maxsize=1)
def contact_phones() -> frozenset[str]:
    """Phone numbers of the contact sources, normalised."""
    texts = _texts()
    return frozenset(p for sid in CONTACT_SOURCE_IDS for p in phones_in(texts.get(sid, "")))


@lru_cache(maxsize=1)
def allowed_hosts() -> frozenset[str]:
    hosts = {_host(e["url"]) for e in _index().values() if e.get("url", "").startswith("https://")}
    return frozenset(h for h in hosts | EXTRA_HOSTS if h)


def host_allowed(host: str) -> bool:
    host = _host(host)
    return any(host == h or host.endswith("." + h) for h in allowed_hosts())


def _flatten(value, key: str | None = None) -> Iterable[str]:
    if key in _SKIP_KEYS:
        return
    if isinstance(value, dict):
        for k, v in value.items():
            yield from _flatten(v, k)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _flatten(v)
    elif isinstance(value, str):
        yield value


def allowed_phones(cited_ids: Iterable[str] = ()) -> frozenset[str]:
    """Normalised phone numbers an answer may name: the contact sources plus every cited source (CSS-164)."""
    texts = _texts()
    return contact_phones() | phones_in(" ".join(texts[c] for c in cited_ids if c in texts))


def strip_allowed_phones(text: str, cited_ids: Iterable[str] = ()) -> str:
    """The text without the phone numbers allowed_phones() accepts: an office number written in a cited source
    is not the caller's personal data (C-PII)."""
    allowed = allowed_phones(cited_ids)
    return PHONE_RE.sub(lambda m: " " if normalise_phone(m.group(0)) in allowed else m.group(0), text or "")


def violations(answer: dict, cited_ids: Iterable[str] = ()) -> list[str]:
    """Everything in the answer that is not on the allowlist; an empty list means it may leave."""
    found: list[str] = []
    route = answer.get("route")
    if route is not None and route not in ALLOWED_ROUTES:
        found.append(f"route not allowed: {str(route)[:40]}")

    texts = _texts()
    cited = [c for c in cited_ids if c in texts]
    cited_text = " ".join(texts[c] for c in cited)
    phones = allowed_phones(cited)
    emails = {e.lower() for e in _EMAIL_RE.findall(cited_text)}
    # CSS-164: a host written in a cited source (the cantonal IPV offices) may be named, like its e-mail addresses.
    cited_hosts = {_host(h) for h in _HOST_RE.findall(_EMAIL_RE.sub(" ", cited_text))}

    def allowed(host: str) -> bool:
        return host_allowed(host) or _host(host) in cited_hosts

    cited_squeezed = re.sub(r"\s+", " ", cited_text).lower()
    for text in _flatten(answer):
        for street in _STREET_RE.finditer(text):
            if re.sub(r"\s+", " ", street.group(0)).lower() not in cited_squeezed:
                found.append(f"street address not in a cited source: {street.group(0)[:60]}")
        if m := _TAG_RE.search(text):
            found.append(f"HTML tag: {m.group(0)[:40]}")
        if m := _BAD_SCHEME_RE.search(text):
            found.append(f"link scheme not allowed: {m.group(0)}")
        for email in _EMAIL_RE.findall(text):
            if email.lower() not in emails:
                found.append(f"e-mail address not allowed: {email}")
        without_mail = _EMAIL_RE.sub(" ", text)
        for url in _URL_RE.findall(without_mail):
            if not url.lower().startswith("https://"):
                found.append(f"link not https: {url[:60]}")
            elif not allowed(url):
                found.append(f"link host not allowed: {_host(url)}")
        for host in _HOST_RE.findall(_URL_RE.sub(" ", without_mail)):
            if not allowed(host):
                found.append(f"link host not allowed: {_host(host)}")
        for raw in PHONE_RE.findall(text):
            number = normalise_phone(raw)
            if is_phone(number) and number not in phones:
                found.append(f"phone number not allowed: {raw.strip()}")

    index = _index()
    for s in answer.get("sources") or []:
        if isinstance(s, dict):
            sid, url = s.get("id"), s.get("url") or ""
            if sid not in index:
                found.append(f"unknown source: {str(sid)[:40]}")
            elif url and url != index[sid]["url"]:
                found.append(f"source URL differs from the index: {sid}")
        elif isinstance(s, str) and s not in index:
            found.append(f"unknown source: {s[:40]}")
    return list(dict.fromkeys(found))
