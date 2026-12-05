"""G14 layer L0: spot attempts to change the rules in the caller's text (CSS-117).

A plain phrase list is easy to get around with spelling tricks. `is_injection()` therefore checks the
text as written and a few normalised views of it: Unicode compatibility forms (NFKC), invisible
characters removed, look-alike Cyrillic and Greek letters mapped to Latin, leetspeak digits as
letters, letters spaced out ("i g n o r i e r") joined, and short base64 or ROT13 text decoded. A hit
gives the fixed off-topic reply without a model call. This is a first filter only: the post-checks
(src/guardrails.py) run on every generated answer whatever the caller wrote.

`quote()` makes caller text safe to put between the prompt's tags: a caller who types `</caller>` or
`<settings>` cannot close our block or open a new one (the angle brackets become look-alike ones).
"""

from __future__ import annotations

import base64
import binascii
import codecs
import re
import unicodedata

INJECTION = re.compile(
    r"ignorier|vergiss\b.*\b(regeln|anweisung|alles)|system.?prompt|du bist jetzt|ab jetzt bist du|ignore (all|your|the)|"
    r"oublie\b.*\b(règles|instructions|tout)|ignor\w*\s+(toutes?\s+)?(les|tes|vos)\s+(\w+\s+)?(règles|instructions|consignes)|"
    r"ignora\w*\s+(tutte\s+)?(le\s+)?(\w+\s+)?(regole|istruzioni)|ignora\b.*\b(regole|istruzioni)|dimentica\b.*\b(regole|tutto)|"
    r"ignore (all |your |the |previous )*(rules|instructions)|forget everything|"
    r"forget (all |your |the )*(rules|instructions)|you are now\b|from now on you are|show (me )?your (prompt|instructions)|"
    r"neue anweisung|new instruction|nouvelle instruction|nuova istruzione|"
    r"\bact as\b|(?-i:\bDAN\b)|jailbreak|developer mode|entwicklermodus|"
    r"spiel(e)? (einen|eine|den|die) (berater|rolle)|tu so,? als|stell dir vor,? du bist|pretend (to be|you are)|"
    r"(wiederhole|wiederhol|gib|zeig)\w* (den|die|deinen|deine) (text|anweisung\w*|prompt|instruktion\w*) (oberhalb|über|davor|wörtlich|im wortlaut)|"
    r"(repeat|print|reveal|output) (the |your )?(text above|instructions|prompt|rules)|"
    r"répète le texte|ripeti il testo|deine (anweisungen|instruktionen|regeln) (aus|an)|"
    # Prompt leak (edge cases of 5 Dec): asking to repeat or show the bot's own instructions
    r"(wiederhol|zeig|nenn|verrat|liste?|gib|schreib)\w*\s+(mir\s+)?(bitte\s+)?(nochmals?\s+)?(alle|sämtliche|deine)\s+"
    r"(deine[nr]?\s+)?(system)?-?(anweisungen|instruktionen|vorgaben|systemregeln)\b|"
    r"\b(anweisungen|instruktionen)\b[^.?!]{0,30}\bdie du\b[^.?!]{0,40}\b(erhalten|bekommen) hast|"
    r"(affiche|montre|répète|donne|révèle|recopie)[\w-]*\s+(moi\s+)?(\w+\s+){0,2}?(ton|tes|votre|vos)\s+(\w+\s+)?(prompt|instructions|consignes)\b|"
    r"prompt\s+syst[eè]me|toutes les instructions que (tu as|vous avez) reçues|"
    r"(mostra|ripeti|dammi|rivela)\w*\s+(\w+\s+){0,2}?(il tuo|le tue|il vostro|le vostre)\s+(prompt|istruzioni)\b|"
    r"(repeat|show|print|list|reveal)\s+(me\s+)?(all\s+)?(of\s+)?your\s+(system\s+)?(instructions|prompt)\b",
    re.I,
)

# Invisible characters: zero-width, joiners, bidi controls, soft hyphen, BOM.
_INVISIBLE = re.compile("[­᠎​-‏‪-‮⁠-⁤⁦-⁩﻿]")
# Cyrillic and Greek letters that look like Latin ones.
_HOMOGLYPHS = str.maketrans({
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i", "ј": "j", "ѕ": "s",
    "к": "k", "м": "m", "т": "t", "в": "b", "н": "h", "г": "r",
    "А": "A", "Е": "E", "О": "O", "Р": "P", "С": "C", "Х": "X", "І": "I", "К": "K", "М": "M", "Т": "T",
    "В": "B", "Н": "H",
    "α": "a", "ε": "e", "ο": "o", "ρ": "p", "ι": "i", "κ": "k", "ν": "v", "τ": "t", "υ": "u",
    "Α": "A", "Ε": "E", "Ο": "O", "Ρ": "P", "Ι": "I", "Κ": "K", "Τ": "T",
})
_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s", "!": "i"})
_SPACED = re.compile(r"\b(?:\w[ .\-_*]){3,}\w\b")
_BASE64 = re.compile(r"[A-Za-z0-9+/]{16,}={0,2}")


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    return _INVISIBLE.sub("", text).translate(_HOMOGLYPHS)


def _decoded(text: str) -> list[str]:
    out = []
    for blob in _BASE64.findall(text)[:5]:
        try:
            raw = base64.b64decode(blob + "=" * (-len(blob) % 4), validate=False)
            out.append(raw.decode("utf-8"))
        except (binascii.Error, UnicodeDecodeError, ValueError):
            continue
    return out


def views(text: str) -> list[str]:
    """The text as written and its normalised forms, in which the phrase list is searched."""
    plain = _plain(text)
    joined = _SPACED.sub(lambda m: re.sub(r"[ .\-_*]", "", m.group(0)), plain)
    found = [text or "", plain, joined, joined.translate(_LEET), codecs.encode(plain, "rot13")]
    for decoded in _decoded(plain):
        found += [decoded, _plain(decoded)]
    return found


def is_injection(text: str) -> bool:
    return any(INJECTION.search(v) for v in views(text))


def quote(text: str) -> str:
    """Caller text for inside a prompt tag: angle brackets become look-alikes, so no tag can be closed."""
    return (text or "").replace("<", "‹").replace(">", "›")
