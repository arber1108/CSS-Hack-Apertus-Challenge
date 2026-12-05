"""Is this caller turn written Swiss German? (CSS-88, hard rule 9, guardrails.md G11)

Fixed replies (handover, clarify, medical, out of scope, empathy) have a written Swiss German
variant (CSS-89 to CSS-91). To pick it, the bot must know the caller writes Swiss German. The
language code cannot tell: the STT reports "de" for Swiss German speech and writes standard German
(src/stt/service.py, `_language`), the UI only sends "de". So this module reads the **text**.

Spoken Swiss German therefore mostly comes back as standard German text and gets standard German
fixed replies; typed Swiss German (chat) gets the Swiss German ones. A hint that names Swiss German
("gsw", "de-CH-VS") counts on its own.

`detect_language()` in src/guardrails.py stays as it is: C-LANG relies on it and treats Swiss
German as "de".

    from src.dialect import is_swiss_german
    is_swiss_german("Wie vill muess i zahle?")        # True
    is_swiss_german("Wie viel muss ich zahlen?")      # False
"""

from __future__ import annotations

import re

from src.guardrails import detect_language

# Marker words of written Swiss German. Only words that are NOT also standard German words (no
# "mir", "zahle", "will", "denn"). French and Italian lookalikes ("i", "e", "de", "mi", "au") are
# safe because a French or Italian turn is ruled out first (detect_language). Taken from the
# 17 `gsw` cases of data/synthetic_text/testset.json (the 10 CSS transcripts in data/*.txt are
# Standard German model transcripts, their Swiss German line is still empty) and the `gsw` lines
# of data/router/examples.jsonl.
SWISS_GERMAN_MARKERS: frozenset[str] = frozenset(
    # Shared by most regions (Zurich, Basel, Central Switzerland): verbs.
    "isch nöd nid nüt öppis öpper chli gsi hät het han ha hesch häsch hend händ hani "
    "chan cha chasch chönd chöit chönnt chönted chönntet chunt chum chunnt "
    "mues muess muesch müend wott wotsch wetti söll sött söttet gang gah gaht git gits "
    "gno gseit gmacht übercho becho bechunnt zahlä zale näh nä empfähle würdsch würdisch dörf dörfi "
    # Pronouns and articles ("i ha", "mini Franchise", "d Rächnig", "e Rächnig", "dr Franchise").
    "i mi mini mis dini sini d s e dr em dä de "
    # Small words ("au" = auch, "uf" = auf, "vo" = von, "bi" = bei/bin, "vill"/"viu" = viel).
    "au scho fasch jetz jez eifach eifacher kei verstah churz nüme meh vill viu wieviu wiviu uf vo bi no nonig offe welli weli "
    "höchi tüüfi tüfi "
    "säuber sälber sälbscht "
    # Nouns as people write them in Swiss German.
    "rächnig rächnige rechnig stutz franke dokter chrankekasse krankekasse versicherig "
    "grundversicherig zuesatzversicherig zusatzversicherig prämieverbilligung uusbildig usbildig "
    "johr abig nüüni sälbstbehalt säubstbehaut modäll hausarztmodäll ibuprofe "
    # Bern (l-vocalisation: säuber, viu, Säubstbehaut; Grüessech, Dir-form chöit).
    "grüessech grüessi grüezi säged säget "
    # Valais and Central Switzerland ("Johr", "nöchsts", "erschte", "blibt", "hange").
    "nöchsts nöchst nächscht erschte blibt hange zwöi jedi ufneh wächsle"
    .split()
)

MIN_MARKERS = 2
# Hyphenated words stay one token ("E-Mail" is not the article "e"); abbreviations ("d.h.", "z.B.",
# "u.a."), "Dr." and links are removed first so their single letters do not count.
_WORD = re.compile(r"[a-zäöüàâçéèêëîïôûù]+(?:-[a-zäöüàâçéèêëîïôûù]+)*", re.IGNORECASE)
_ABBREVIATION = re.compile(r"\b(?:[a-zäöü]{1,2}\.){2,}|\bdr\.|\S+://\S+|www\.\S+", re.IGNORECASE)


def markers(text: str) -> set[str]:
    """The distinct Swiss German marker words in the text (lower case)."""
    words = {w.lower() for w in _WORD.findall(_ABBREVIATION.sub(" ", text or ""))}
    return words & SWISS_GERMAN_MARKERS


def hint_is_swiss_german(hint: str | None) -> bool:
    """'gsw', 'gsw-CH', 'de-CH-VS' count; 'de', 'de-CH', 'fr' do not."""
    h = (hint or "").lower()
    return h.startswith("gsw") or (h.startswith("de-ch-") and len(h) > len("de-ch-"))


def is_swiss_german(text: str, hint: str | None = None) -> bool:
    """True when the turn is Swiss German: a Swiss German hint, or 2+ distinct marker words.

    French, Italian and English text never counts, whatever the hint says.
    """
    lang = detect_language(text or "")
    if lang in ("fr", "it", "en"):
        return False
    if hint_is_swiss_german(hint):
        return True
    return len(markers(text)) >= MIN_MARKERS


__all__ = ["MIN_MARKERS", "SWISS_GERMAN_MARKERS", "hint_is_swiss_german", "is_swiss_german", "markers"]
