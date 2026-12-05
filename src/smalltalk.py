"""Smalltalk replies (CSS-157): one short, friendly 8B sentence plus a fixed hint, guarded in code.

The router labels a turn `smalltalk` (CSS-156) when it is only a greeting, "how are you", thanks or
"who are you". Then the 70B, the search, the calculator and the fact check are skipped: Apertus 8B
writes one short sentence in the caller's language, and the code appends the fixed hint sentence
("I help with Franchise and Selbstbehalt", `smalltalk_hint` in src/safe_templates.py).

The model sentence is never trusted. `guard()` rejects it when it holds a digit, a number word, an
amount or percent sign, a topic word (Franchise, Selbstbehalt, Prämie ...), a medical or
recommendation word, a model or technology name, more than two sentences or 200 characters, or
when it is in another language. A rejected sentence, an empty reply or a gateway error or timeout
gives the fixed `smalltalk` template instead. Only the hint sentence may name Franchise and
Selbstbehalt, never the model.

Pure noise ("test test", "tach tach tach", src/noise.py) never gets here: it is answered with the
fixed clarify text before the router, without any model call.

    text, guard_reason = smalltalk_reply("Hoi zäme", "gsw", call)
"""

from __future__ import annotations

import re
from collections.abc import Callable

from src.guardrails import detect_language
from src.out_of_scope import detect_english
from src.router.core import (
    _SMALLTALK_TOPIC,  # the words that turn a smalltalk label into `answer`
)
from src.router.errors import RouterError
from src.router.medical import check_medical
from src.safe_templates import template

Message = dict[str, str]
JsonCall = Callable[[list[Message], dict, bool], dict]

MAX_CHARS = 200
MAX_SENTENCES = 2
KEYS = ("gsw", "de", "fr", "it", "en")

SCHEMA = {
    "type": "object",
    "properties": {"reply": {"type": "string", "maxLength": 260}},
    "required": ["reply"],
    "additionalProperties": False,
}

_LANGUAGE_NAME = {
    "gsw": "Schweizerdeutsch (Mundart, so wie der Kunde schreibt), Höflichkeitsform «Si»",
    "de": "Hochdeutsch (Schweizer Schreibweise, kein ß), Höflichkeitsform «Sie»",
    "fr": "Französisch, Höflichkeitsform «vous»",
    "it": "Italienisch, Höflichkeitsform «Lei»",
    "en": "Englisch",
}

SYSTEM = (
    "Du bist der Sprachassistent der CSS Krankenversicherung. Der Kunde macht Smalltalk: Gruss, Frage nach "
    "dem Befinden, Dank, Verabschiedung oder die Frage, wer du bist.\n"
    "Antworte mit EINEM kurzen, freundlichen Satz (höchstens 15 Wörter) auf {language}.\n"
    "Regeln:\n"
    "- Geh nur freundlich auf den Smalltalk ein.\n"
    "- Keine Zahlen, keine Beträge, keine Fakten, keine Fachbegriffe (Franchise, Selbstbehalt, Prämie), "
    "keine Empfehlung, keine medizinische Aussage, keine Gegenfrage.\n"
    "- Fragt der Kunde, wer du bist: Sag, dass du der Sprachassistent der CSS bist. Keine Modellnamen, keine Technik.\n"
    "- Den Hinweis, wobei du hilfst, hängt das System selbst an. Schreib ihn nicht.\n"
    'Antworte nur als JSON: {{"reply": "<dein Satz>"}}'
)

# Two fixed examples so the 8B sees the length and tone; the language instruction above still wins.
_SHOTS: tuple[tuple[str, str], ...] = (
    ("Hoi, wie gahts?", "Merci, mir gaht's guet!"),
    ("Thanks a lot!", "You're very welcome!"),
)

# --- language of the smalltalk turn ------------------------------------------------------------------
# Short turns ("ça va?", "Come stai?") carry too few stop words for the general language check
# (src/guardrails.py detect_language), so smalltalk has its own cue words. First match wins, in this order.
_CUES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("fr", re.compile(r"\b(?:ça va|ca va|bonjour|bonsoir|salut|merci beaucoup|merci bien|comment allez|comment vas|"
                      r"qui êtes|qui es-tu|qui es tu|bonne journée|au revoir|vous|tu vas)\b", re.IGNORECASE)),
    ("it", re.compile(r"\b(?:come stai|come sta|come va|ciao a tutti|grazie|buongiorno|buonasera|tutto bene|chi sei|"
                      r"chi è lei|arrivederci)\b", re.IGNORECASE)),
    ("en", re.compile(r"\b(?:what'?s up|wassup|how are you|how's it going|who are you|thanks|thank you|hi there|"
                      r"hello there|good morning|good evening|have a nice|bye|cheers)\b", re.IGNORECASE)),
    ("gsw", re.compile(r"\b(?:hoi|sali|salü|grüezi|grüessech|zäme|mitenand|bisch|gaht|gahts|gaht's|gohts|goht's|"
                       r"merci vielmal|merci|isch|guet|öppis|nöd|nid|tschau|adie|uf widerluege)\b", re.IGNORECASE)),
)


def smalltalk_language(text: str, lang: str, dialect: bool) -> str:
    """'gsw' | 'de' | 'fr' | 'it' | 'en' for a smalltalk turn. `lang`/`dialect` come from respond()."""
    for key, cue in _CUES:
        if cue.search(text):
            return key
    if lang == "de":
        return "gsw" if dialect else "de"
    return lang if lang in KEYS else "de"


# --- does a turn look like smalltalk? (before the follow-up rewrite, CSS-150) --------------------------
# «Merci, das hät mer gholfe!» or «ça va?» after a bot turn hold a word that points back ("das", "ça"), so the
# follow-up rewrite (src/follow_up.py) would turn them into a question about the last topic. A short turn
# that is a smalltalk phrase and nothing else is left as it is, so the router can call it `smalltalk`.
_PHRASE = re.compile(
    r"\b(?:merci(?: vielmal| viu mau| beaucoup| bien)?|danke(?: vielmal| schön| sehr)?|vielen dank|thanks?(?: a lot)?|"
    r"thank you|grazie(?: mille)?|ça va|ca va|wie gaht'?s?|wie gohts?|wie goht's|wie geht'?s|wie geht es|"
    r"how are you|how's it going|come stai|come va|tutto bene|hoi|hallo|hello|hi|hey|salut|sali|salü|bonjour|"
    r"bonsoir|ciao|grüezi|grüessech|guten (?:tag|morgen|abend)|was geht(?: ab)?|what'?s up|alles klar|"
    r"wer bisch|wer bist|who are you|qui êtes|qui es-tu|chi sei|tschüss|tschau|bye|adieu|au revoir|"
    r"arrivederci|super|perfekt|toll|cool|parfait|perfetto|great|zäme|zusammen|mitenand)\b",
    re.IGNORECASE,
)
_QUESTION_WORD = re.compile(
    r"\b(?:wie|was|wer|wo|wann|warum|wieso|weshalb|welche[rsnm]?|wieviel|wie viel|wele|wär|wänn|"
    r"comment|combien|quand|pourquoi|quel(?:le)?s?|que|quoi|qui|come|quanto|quando|perché|quale|cosa|chi|"
    r"how|what|when|why|which|who|where|und|and|et|aber|but|mais|ma|e)\b",
    re.IGNORECASE,
)
_MAX_SMALLTALK_WORDS = 8


def looks_like_smalltalk(text: str) -> bool:
    """True for a short turn that is only smalltalk phrases ("ça va?", "Merci, das hät mer gholfe!").

    Any digit, topic or cost word (the router's smalltalk rule), a question word left after the phrase, or
    more than 8 words: False, so "Danke, und wie isch das bi Kinder?" is still rewritten (CSS-150)."""
    if len(text.split()) > _MAX_SMALLTALK_WORDS or _SMALLTALK_TOPIC.search(text) or not _PHRASE.search(text):
        return False
    return not _QUESTION_WORD.search(_PHRASE.sub(" ", text))


def base_of(key: str) -> str:
    return "de" if key == "gsw" else key


# --- guard ---------------------------------------------------------------------------------------
_NUMBER_WORDS = re.compile(
    r"\b(?:zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|elf|zwölf|zwanzig|dreissig|hundert|tausend|"
    r"zwöi|zwoi|drü|füf|sächs|sibe|nüün|zäh|hundert|tuusig|"
    r"deux|trois|quatre|cinq|six|sept|huit|neuf|dix|cent|mille|"
    r"tre|quattro|cinque|sette|otto|nove|dieci|cento|mila|mille|"
    r"two|three|four|five|six|seven|eight|nine|ten|hundred|thousand|"
    r"prozent|pour ?cent|per ?cento|percent|million\w*|milliard\w*)\b",
    re.IGNORECASE,
)
_TERMS = re.compile(
    r"chf|fr\.|%|franken|franke|francs?\b|franchi\b|rappen|"
    r"franchise|franschise|s[äe]lbstbehalt|selbstbeteiligung|kostenbeteiligung|jahresmaximum|pr[äa]e?mie|"
    r"quote-part|participation aux co[ûu]ts|\bprimes?\b|franchigia|aliquota|partecipazione|\bpremi[ou]?\b|"
    r"deductible|co-?pay\w*|premium|cost[ -]sharing|grundversicherung|grundversicherig|assurance de base|"
    r"assicurazione di base|basic insurance",
    re.IGNORECASE,
)
_ADVICE = re.compile(r"empfehl|rate ihnen|rat ich|recommand|conseill|consigli|recommend|advise|lohnt|vaut la peine|conviene",
                     re.IGNORECASE)
_TECH = re.compile(r"apertus|\bllm\b|sprachmodell|language model|modèle de langue|modello linguistico|"
                   r"\bgpt|openai|chatgpt|künstliche intelligenz|\bki\b|\bai\b|\bia\b|neural|algorithm", re.IGNORECASE)
_SENTENCE_END = re.compile(r"[.!?…]+(?=\s|$)")


def _sentences(text: str) -> int:
    return max(1, len(_SENTENCE_END.findall(text.strip())))


def guard(reply: str, key: str) -> str | None:
    """Why the model sentence cannot be shown, or None when it is fine."""
    text = (reply or "").strip()
    if not text:
        return "empty"
    if len(text) > MAX_CHARS or _sentences(text) > MAX_SENTENCES or "\n" in text:
        return "too_long"
    if re.search(r"\d", text) or _NUMBER_WORDS.search(text):
        return "number"
    if _TERMS.search(text):
        return "term"
    if check_medical(text):
        return "medical"
    if _ADVICE.search(text):
        return "recommendation"
    if _TECH.search(text):
        return "technical"
    if re.search(r"https?:|www\.|@|<|>", text):
        return "link"
    got = "en" if detect_english(text) else detect_language(text)
    if got and got != base_of(key):
        return "language"
    return None


def messages(text: str, key: str) -> list[Message]:
    out: list[Message] = [{"role": "system", "content": SYSTEM.format(language=_LANGUAGE_NAME[key])}]
    for user, reply in _SHOTS:
        out += [{"role": "user", "content": user}, {"role": "assistant", "content": '{"reply": "' + reply + '"}'}]
    out.append({"role": "user", "content": text.strip()})
    return out


def smalltalk_reply(text: str, key: str, call: JsonCall) -> tuple[str, str | None]:
    """(reply text, guard reason). Reason None: the 8B sentence plus the fixed hint was used."""
    lang, dialect = base_of(key), key == "gsw"
    try:
        data = call(messages(text, key), SCHEMA, True)
        reply = str((data or {}).get("reply") or "").strip().strip('"').strip()
    except (RouterError, TimeoutError, OSError):
        return template("smalltalk", lang, dialect), "error"
    reason = guard(reply, key)
    if reason:
        return template("smalltalk", lang, dialect), reason
    return f"{reply} {template('smalltalk_hint', lang, dialect)}", None


__all__ = ["KEYS", "MAX_CHARS", "SCHEMA", "base_of", "guard", "looks_like_smalltalk", "messages", "smalltalk_language", "smalltalk_reply"]
