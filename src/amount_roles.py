"""Which amount belongs to which word: the Franchise or the bill (CSS-138).

"300 Franken Franchise und 1000 Franken Kosten" names the Franchise before its amount, so "the next number
after Franchise" is wrong. Each amount is paired with the keyword next to it, on either side. Used for the
caller's words (src/answer.py) and to check the answer text (C-NUM in src/guardrails.py, CSS-141).
"""

from __future__ import annotations

import re

from src.stt.amounts import _CURRENCY, _PERCENT, _TOKEN as _AMOUNT_TOKEN, _compose, _digit_value, _word_values

# A Franchise word, also as the STT writes it ("Froschiesa", "Franschise").
FRANCHISE_WORD = re.compile(r"\b(?:franchi\w*|fran?s?chi\w*|fr\w{0,2}schi\w*|deductible\w*)", re.IGNORECASE)
# "und", a comma or a full stop end the pairing.
_BILL_WORD = re.compile(r"kost|chöst|chost|rechn|rächn|bill|cost|invoice|factur|fattur|frais|spese", re.I)
# CSS-145: "angerechnet", "berechnet", "rechnen" are verbs, not a bill ("schon 1000 angerechnet").
_RECKON_VERB = re.compile(r"^(?!.*(?:rechnung|rechnig|rächnig)).*(?:rechn|rächn)", re.I)
_PAIR_STOP = {",", ";", ".", "?", "!", "und", "u", "and", "et", "e", "ed", "aber", "but", "mais", "ma", "plus",
              "davon", "dont", "sowie"}
_PAIR_JOIN = {"und", "et", "e", "and"}  # inside a written number: "mille e cinquecento"
_PAIR_GAP = 4  # filler words between a keyword and its amount: "d Franchise erhöhe oder lieber bi 300"


def _pair_items(turn: str) -> list[tuple[str, float | None]]:
    """The turn as ("amount", value), ("franchise", None), ("bill", None), ("stop", None) or ("skip", None)."""
    tokens = _AMOUNT_TOKEN.findall(turn.lower())
    items: list[tuple[str, float | None]] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        digit = _digit_value(tok)
        words = None if digit is not None else _word_values(tok)
        if digit is not None or words is not None:
            values = [digit] if digit is not None else [v for v in words if v is not None]
            i += 1
            while digit is None and i < len(tokens):  # a written number can span tokens: "trois cents"
                nxt = _word_values(tokens[i])
                if nxt is None and tokens[i] in _PAIR_JOIN and i + 1 < len(tokens) and _word_values(tokens[i + 1]):
                    i += 1
                    continue
                if nxt is None:
                    break
                values.extend(v for v in nxt if v is not None)
                i += 1
            value = values[0] if digit is not None else _compose(values)
            percent = i < len(tokens) and tokens[i] in _PERCENT
            small_word = digit is None and value < 20  # "eine Franchise", "zwei Rechnungen": no amount
            items.append(("skip", None) if percent or small_word else ("amount", value))
            continue
        if tok in _CURRENCY:
            items.append(("skip", None))
        elif FRANCHISE_WORD.match(tok):
            items.append(("franchise", None))
        elif _BILL_WORD.search(tok) and not _RECKON_VERB.search(tok):
            items.append(("bill", None))
        elif tok == "." and items and i > 0 and tokens[i - 1] in _CURRENCY:  # "300 Fr. Franchise"
            items.append(("skip", None))
        elif tok in _PAIR_STOP:
            items.append(("stop", None))
        else:
            items.append(("skip", None))
        i += 1
    return items


def _neighbour(items: list[tuple[str, float | None]], k: int, step: int) -> int | None:
    """The first item next to k in one direction that is no filler word, if it is close enough."""
    j, gap = k + step, 0
    while 0 <= j < len(items):
        kind = items[j][0]
        if kind == "stop":
            return None
        if kind != "skip":
            return j
        gap += 1
        if gap > _PAIR_GAP:
            return None
        j += step
    return None


def paired_amounts(turn: str, keyword: str) -> list[float]:
    """The amounts the caller tied to `keyword` ("franchise" or "bill"), in the order said.

    An amount between two keywords ("300 Franchise 1000 Kosten", "Franchise 300 Rechnung 1000") goes to
    the keyword on the other side only if that keyword has no amount of its own further out."""
    items = _pair_items(turn)
    other = "bill" if keyword == "franchise" else "franchise"

    def taken(a: int, step: int) -> bool:
        b = _neighbour(items, a, step)
        if b is None or items[b][0] != other:
            return False
        c = _neighbour(items, b, step)
        return c is None or items[c][0] != "amount"

    found: list[float] = []
    for k, (kind, _) in enumerate(items):
        if kind != keyword:
            continue
        sides = []
        for step in (1, -1):  # after the word first: "Franchise 2'500, davon 500 bezahlt" -> 2'500
            j = _neighbour(items, k, step)
            if j is not None and items[j][0] == "amount" and not taken(j, step):
                sides.append(items[j][1])
        found.extend(v for v in sides if v not in found)
    return found
