"""Turns without a question (G10): "test, test test", "äh", "hallo?", "123", "asdf" (5 Dec).

Such a turn must not reach the router or Apertus: the 8B may label it `answer`, and then the 70B
writes a generated text after 10 to 20 s. A deterministic check answers at once with the fixed
"clarify_unclear" text (src/safe_templates.py), which asks for the question in one sentence.

Fires when one word is repeated ("Tach, tach, tach."), or when every word is filler (test words, greetings, hesitation sounds, yes/no), a bare
number or has no vowel at all (keyboard mash). After a bot turn, yes/no, numbers and vowel-less
words count as possible answers and let the turn through. Any other word, e.g. "Franchise", lets the turn
through, so a real question is never caught.

    if is_noise("Test, test, test"):
        ...
"""

from __future__ import annotations

import re

from src.out_of_scope import (
    _IN_SCOPE,  # Franchise, Selbstbehalt ...: a repeated topic word is a question
)

_FILLER = frozenset(["test", "tests", "testing", "teste", "testen", "getestet", "check", "checking", "mikrofon", "mikro", "micro", "microphone", "microfono", "probe", "probe", "hallo", "halo", "hello", "hi", "hey", "hoi", "hoii", "salü", "sali", "grüezi", "grüessech", "gruezi", "servus", "ciao", "salut", "bonjour", "bonsoir", "buongiorno", "tach", "tag", "moin", "guten", "guete", "morgen", "morge", "abend", "abig", "äh", "ähm", "aeh", "aehm", "eh", "ehm", "em", "hm", "hmm", "hmmm", "mmh", "uh", "uhm", "um", "euh", "ehm", "boh", "eins", "zwei", "drei", "vier", "one", "two", "three", "un", "deux", "trois", "uno", "due", "tre", "asdf", "qwertz", "qwerty", "bla", "blabla", "lol"])
# Answers to the bot's last question ("Wurde schon etwas angerechnet?" - "Nein.", "Rechnung?" - "800"):
# noise only when the bot has not asked anything yet.
_ANSWERS = frozenset(["ok", "okay", "oke", "ja", "jo", "jaa", "genau", "nein", "nei", "nö", "yes", "no", "oui", "non", "si", "sì"])
_WORD = re.compile(r"[^\W_]+", re.UNICODE)
_VOWEL = re.compile(r"[aeiouyäöüàâéèêëîïôûùò]", re.IGNORECASE)


def is_noise(text: str, follow_up: bool = False) -> bool:
    """True when the turn has no word that could carry a question.

    `follow_up`: the bot already said something in this conversation, so "Nein" or "800" may answer it."""
    words = _WORD.findall(text.lower())
    if not words:
        return not follow_up  # only punctuation or emoji
    # One word said again and again ("Tach, tach, tach, tach, tach.", 5 Dec): noise unless it is a topic
    # word ("Franchise? Franchise?") or, after a bot turn, an answer ("Nein, nein.", "800 800").
    repeated = len(words) >= 2 and len(set(words)) == 1 and not _IN_SCOPE.search(words[0])
    if repeated and not (follow_up and (words[0] in _ANSWERS or words[0].isdigit())):
        return True
    if follow_up:
        return all(w in _FILLER and w not in _ANSWERS for w in words) and not any(w.isdigit() for w in words)
    return all(w in _FILLER or w in _ANSWERS or w.isdigit() or not _VOWEL.search(w) for w in words)
