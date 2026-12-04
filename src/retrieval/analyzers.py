"""Language-specific text analysis behind one small interface.

An analyzer turns text into index terms. German comes first; French and Italian use the generic
analyzer until they get their own (add a class, register it in `ANALYZERS`; the rest of the
search does not change). bge-m3 is multilingual and needs nothing per language.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Protocol


class Analyzer(Protocol):
    def tokenize(self, text: str) -> list[str]: ...


_WORD = re.compile(r"[^\W_]+", re.UNICODE)


def fold(word: str) -> str:
    """Lower case, ae/oe/ue and umlauts to one form, accents removed (é -> e)."""
    word = word.lower().replace("ß", "ss")
    word = word.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue")
    word = unicodedata.normalize("NFKD", word)
    return "".join(c for c in word if not unicodedata.combining(c))


class GenericAnalyzer:
    """Words, folded, stop words removed, no stemming."""

    stopwords: frozenset[str] = frozenset()

    def tokenize(self, text: str) -> list[str]:
        words = (fold(w) for w in _WORD.findall(text))
        return [self.stem(w) for w in words if w not in self.stopwords and (len(w) > 1 or w.isdigit())]

    def stem(self, word: str) -> str:
        return word


_DE_STOP = frozenset(
    "der die das den dem des ein eine einen einem einer eines und oder aber auch als an auf aus bei bis "
    "durch fuer gegen in im ins mit nach nur ohne um von vom vor zu zum zur ueber unter wie wo was wer "
    "wenn dass ist sind war wird werden hat haben kann koennen muss muessen soll sollen ich du er sie es "
    "wir ihr mein dein sein ihre ihren ihrem ihrer sich nicht kein keine dann denn so da hier noch schon "
    "mir mich dir dich uns bin bist sei dieser diese dieses diesem diesen man".split()
)
_DE_SUFFIXES = ("ungen", "ung", "heit", "keit", "lich", "isch", "ern", "en", "er", "es", "em", "e", "n", "s")


class GermanAnalyzer(GenericAnalyzer):
    """German: folded umlauts, stop words, light suffix stripping (no external stemmer needed).

    Light on purpose: STT transcripts of Swiss German spell words in many ways, so the
    embedding half of the search carries the fuzzy matching, BM25 carries exact terms.
    """

    stopwords = _DE_STOP

    def stem(self, word: str) -> str:
        for suffix in _DE_SUFFIXES:
            if word.endswith(suffix) and len(word) - len(suffix) >= 4:
                return word[: -len(suffix)]
        return word


ANALYZERS: dict[str, Analyzer] = {"de": GermanAnalyzer()}
DEFAULT_ANALYZER: Analyzer = GenericAnalyzer()


def analyzer_for(lang: str) -> Analyzer:
    return ANALYZERS.get(lang, DEFAULT_ANALYZER)


_MARKERS = {
    "de": _DE_STOP,
    "fr": frozenset("le la les un une des du de et ou est sont que qui quoi quel quelle quels pour par dans avec sans sur au aux ce cette mon ma mes je tu il elle nous vous comment combien pas ne".split()),
    "it": frozenset("il lo la gli le un una uno dei del della delle e o che chi quale quali per con senza su nel nella come quanto non sono mio mia miei io tu lui noi voi".split()),
}


def detect_lang(text: str) -> str | None:
    """Guess de/fr/it from stop words; None if unclear. Only used to steer the keyword half of the search."""
    words = [fold(w) for w in _WORD.findall(text)]
    counts = {lg: sum(w in {fold(m) for m in ms} for w in words) for lg, ms in _MARKERS.items()}
    best = max(counts, key=counts.get)
    runner_up = sorted(counts.values())[-2]
    return best if counts[best] > runner_up else None
