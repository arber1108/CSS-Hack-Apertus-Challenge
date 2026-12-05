"""How the caller feels this turn (CSS-65, guardrails.md G15): neutral, confused, frustrated, distressed.

Decided by Piri (4 Dec): a pure Python pre-check, no extra Apertus call and no change to the router.
It looks at the wording of the current turn and at the caller's earlier turns in the history that the
browser sends along (CSS-27). The state is recomputed every turn and never stored, logged or shown as a
label (hard rule 4, AD10): `respond()` uses it only to pick a fixed sentence and a brief.

    from src.emotion import detect
    mood = detect("Ich verstehe das immer noch nicht.", history)
    mood.state         # "confused"
    mood.offer_contact # True from the second frustrated turn in a row, or when distressed

Order when several match: distressed > frustrated > confused (the strongest need wins).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

NEUTRAL, CONFUSED, FRUSTRATED, DISTRESSED = "neutral", "confused", "frustrated", "distressed"
STATES = (NEUTRAL, CONFUSED, FRUSTRATED, DISTRESSED)

_I = re.IGNORECASE

# Money worries, fear, being overwhelmed. Health fears are caught earlier by the medical check (G2).
_DISTRESSED = re.compile(
    r"\b(kann|cha|chan|chönd?)\b.{0,30}\b(nicht|nöd|nid|ned|nüd)\b.{0,15}\b(be)?zahl\w*|"
    r"\b(kein|keis|nöd|nid)\b.{0,5}\b(geld|gäld|stutz)\b|\bpleite\b|\bschulden\b|\bbetreibung\b|"
    r"\bangst\b|\bpanik\b|verzweif\w*|überforder\w*|\b(weiss|weis)\b.{0,12}\b(nicht|nöd|nid)\b.{0,6}\b(mehr|meh|nüm|nümm)\b.{0,6}\bweiter|"
    r"\b(mache?|mach)\b.{0,10}\bsorgen\b|\bsorgen\b.{0,10}\b(mache?|mach)\b|\bgestresst\b|"
    r"\b(peux|pourrai)\s+pas\s+payer|\bpas les moyens\b|\bpas d'argent\b|\bdettes?\b|\bpeur\b|angoiss\w*|\bpaniqu\w*|"
    r"désespér\w*|\bdébordée?\b|\bstressée?\b|"
    r"\bnon (posso|riesco a) pagare|\bnon ho (i )?soldi\b|\bdebiti\b|\bpaura\b|\bangosci\w*|disperat\w*|"
    r"\bnon ce la faccio\b|\bpreoccupat\w*",
    _I,
)
# Anger at the bot or the situation, insults, "I asked that already".
_FRUSTRATED = re.compile(
    r"lächerlich|lächerli\b|\bfrech\b|unverschämt|verarsch\w*|\bschei(ss|ß)\w*|\bschiiss?\w*|\bmist\b|\bnervt?\b|nervig|"
    r"\bbringt\b.{0,10}\b(nichts|nüt|nix)\b|\bnutzlos\b|\bsinnlos\b|\bunnütz\w*|\bblöd\w*|\bdumm\w*|\bidiot\w*|"
    r"\bverdammt\w*|\bhuere\b|\bgopf\w*|\bsäich\b|\bseich\b|"
    r"\b(zum|zom)\b.{0,6}\b(x-ten|dritten|zweiten|wiederholten|hundertsten)\b.{0,4}\b(mal|mol)\b|"
    r"\b(schon|scho|bereits)\b.{0,10}\b(zweimal|dreimal|x-?mal|mehrmals|zwöimol|drüümol)\b|"
    r"\b(hab|habe|ha|han)\b.{0,12}\b(schon|scho|bereits)\b.{0,6}\b(gesagt|gseit|gefragt|gfragt)\b|"
    r"\b(beantworte|antworte|säg)\b.{0,10}\b(doch|endlich|eifach)\b|\bkeine antwort\b|\bfrustrier\w*|"
    r"\bridicule\b|n'importe quoi|\bmerde\b|\binutile\b|\bénerv\w*|\bj'en ai marre\b|\bras le bol\b|"
    r"\b(déjà|deja)\b.{0,10}\b(demandé|dit)\b|\bfrustr\w*|"
    r"\bridicol\w*|\bassurd\w*|\bche schifo\b|\bstufo\b|\bstufa\b|\bcavolo\b|\bgià\b.{0,10}\b(chiesto|detto)\b",
    _I,
)
# The caller does not understand the explanation.
_CONFUSED = re.compile(
    r"\b(versteh\w*|verstoh\w*|verstand\w*|kapier\w*|check\w*|begriff\w*)\b.{0,25}\b(nicht|nöd|nid|ned|nüd|nüt|nix|nichts)\b|"
    r"\b(nicht|nöd|nid|ned)\b.{0,6}\b(verstanden|verstande|kapiert|gecheckt)\b|\bnur bahnhof\b|"
    r"\bwas\b.{0,4}\b(heisst|heißt|bedeutet|meinsch|meinen sie)\b.{0,4}\b(das|dass|des)\b|\bwie bitte\b|"
    r"^\s*hä\s*\??\s*$|\b(zu|z|so|z'|ziemlich)\s*(kompliziert|komplex|kompliziät)\b|"
    r"\b(einfacher|eifacher|eifach|simpler)\b.{0,15}\b(erklär\w*|säge|sagen)\b|\b(nochmals|nomal|nomol|noch mal|nochmal)\b.{0,15}\b(erklär\w*)\b|"
    r"\bverwirr\w*|"
    r"\bje (ne )?(comprends|comprend|pige)\s+(pas|rien)\b|\bpas compris\b|\b(trop )?compliqué\b|\bplus simple\w*|"
    r"\bje suis (perdu|perdue|confus|confuse)\b|"
    r"\bnon (ho )?capi(to|sco)\b|\btroppo complicat\w*|\bpiù semplice\w*|\bsono confus\w*",
    _I,
)
_SHOUT = re.compile(r"!{2,}|\?{3,}")
_CAPS_WORD = re.compile(r"\b[A-ZÄÖÜ]{4,}\b")
_WORD = re.compile(r"[a-zäöüàâçéèêëîïôûùœ]{3,}")
_STOP = set(
    "der die das und ist ich mir wie was wer wenn dann aber auch noch mal mit für von bei zum zur den dem"
    " isch han hani mini dini scho nöd nid ned vo bi"
    " les des une est que qui pour avec pas vous mon"
    " gli una per con che non sono".split()
)
REPEAT_SIMILARITY = 0.6
_BARE_WORDS = 8


@dataclass(frozen=True)
class Mood:
    """The result for one turn. Never logged or returned to the client as a label (G15)."""

    state: str = NEUTRAL
    offer_contact: bool = False  # second frustrated turn in a row, or distressed
    bare: bool = False  # the turn is only a reaction ("Das verstehe ich nicht.") without a new question
    repeated: bool = False  # confused only because the same question came again, not by its words


def _tokens(text: str) -> set[str]:
    return {t for t in _WORD.findall((text or "").lower()) if t not in _STOP}


def similar(a: str, b: str) -> bool:
    """Same question asked again: Jaccard overlap of content words >= 0.6, at least 3 words each."""
    ta, tb = _tokens(a), _tokens(b)
    if len(ta) < 3 or len(tb) < 3:
        return False
    return len(ta & tb) / len(ta | tb) >= REPEAT_SIMILARITY


def _wording(text: str) -> str:
    """State from the words of one turn alone."""
    if _DISTRESSED.search(text):
        return DISTRESSED
    if _FRUSTRATED.search(text) or _SHOUT.search(text) or len(_CAPS_WORD.findall(text)) >= 2:
        return FRUSTRATED
    if _CONFUSED.search(text):
        return CONFUSED
    return NEUTRAL


def _state(text: str, earlier: Sequence[str]) -> str:
    """State of `text`, given the caller's earlier turns (oldest first)."""
    state = _wording(text)
    if state in (DISTRESSED, FRUSTRATED):
        return state
    # Asked the same thing again: once is confusion, twice in a row is frustration.
    if earlier and similar(text, earlier[-1]):
        if len(earlier) >= 2 and similar(earlier[-1], earlier[-2]):
            return FRUSTRATED
        return CONFUSED
    return state


def caller_turns(history: Sequence[dict] | None) -> list[str]:
    return [(t.get("content") or "").strip() for t in history or [] if t.get("role") == "user" and t.get("content")]


def detect(text: str, history: Sequence[dict] | None = None) -> Mood:
    """Mood of the current caller turn (see module docstring)."""
    earlier = caller_turns(history)
    state = _state(text, earlier)
    offer = state == DISTRESSED
    if state == FRUSTRATED and earlier:
        offer = _state(earlier[-1], earlier[:-1]) in (FRUSTRATED, DISTRESSED)
    words = (text or "").split()
    bare = state != NEUTRAL and len(words) <= _BARE_WORDS and not re.search(r"\d", text or "") \
        and not similar(text, earlier[-1] if earlier else "")
    repeated = state == CONFUSED and _wording(text) == NEUTRAL
    return Mood(state=state, offer_contact=offer, bare=bare, repeated=repeated)


__all__ = ["CONFUSED", "DISTRESSED", "FRUSTRATED", "Mood", "NEUTRAL", "STATES", "caller_turns", "detect", "similar"]
