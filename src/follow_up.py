"""Follow-up questions that point back to earlier turns (CSS-150).

"Wie alt muss ich für das sein, damit ich das selber entscheiden kann?" only makes sense with the turn
before ("... die Versicherung auf mich selber übernehmen, ohne dass es bei meinen Eltern ist"). The
router and the search read the turn on its own, so "das" stays unresolved: the router abstained and
the caller got the "nicht sicher verstanden" fallback (Alperen's widget test, 5 Dec).

Here Apertus 8B rewrites such a turn into one standalone question, using the recent turns. The
rewrite is only an input for the router and the search, and a reading hint for the answer; the answer
still sees the caller's own words and the history, and every check runs on them as before. It lives
in memory for this one turn and is never logged or returned (CSS-30).

The rewrite is dropped when it brings a number that is in no caller turn, personal data, or an attack
on the rules: then the turn goes on as before, without it.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence

from src.guardrails import all_numbers
from src.injection import is_injection, quote
from src.stt.personal_data import detect_personal_data

Message = dict[str, str]
JsonCall = Callable[[list[Message], dict, bool], dict]

# Words that point back to something said before. A full question with one of them costs one short 8B
# call; a turn without one is never rewritten.
_REFERENCE = re.compile(
    r"\b(?:das|dies(?:e[snmr]?)?|dafür|dafuer|dazu|davon|dabei|damit|darauf|daran|darüber|dort|dann|"
    r"desch|säb|sälb|"  # Swiss German
    r"ça|cela|ceci|celui-ci|celle-ci|ce cas|"
    r"questo|questa|ciò|quello|quella|"
    r"that|this|those|it)\b"
    r"|^\s*(?:und|aber|also|auch|ond|u|et|mais|aussi|e|ma|anche|and|but|what about|und bei|und wenn|et si|e se)\b",
    re.I,
)
_MAX_WORDS = 40
_SHORT_REPLY = 4
_MAX_CHARS = 400
_SCHEMA = {
    "type": "object",
    "properties": {"question": {"type": "string"}},
    "required": ["question"],
    "additionalProperties": False,
}
_SYSTEM = (
    "You help a voicebot about Swiss basic health insurance (Franchise, Selbstbehalt, annual cap). "
    "Rewrite the caller's LAST turn into one standalone question that can be understood without the "
    "conversation. Replace words that point back (das, dafür, es, dort, ça, questo, that, it ...) with what "
    "they mean in the earlier turns. Keep the caller's language, their meaning and their numbers. Do not "
    "answer the question. Do not add facts, amounts, names or advice that are not in the conversation. "
    "If the last turn is already standalone, return it unchanged. "
    'Reply only with JSON: {"question": "..."}'
)


def needs_rewrite(text: str, history: Sequence[Message] | None) -> bool:
    """True for a turn that may point back: there is an earlier caller turn and a reference word."""
    if not any(t.get("role") == "user" and (t.get("content") or "").strip() for t in history or ()):
        return False
    if len(text.split()) > _MAX_WORDS:
        return False
    # CSS-164: a short reply to a question the bot asked ("Basel-Stadt" after "In welchem Kanton wohnen Sie?")
    # has no reference word but only makes sense with that question.
    last_bot = next((t.get("content") or "" for t in reversed(history or ()) if t.get("role") == "assistant"), "")
    if len(text.split()) <= _SHORT_REPLY and last_bot.rstrip().endswith("?"):
        return True
    return bool(_REFERENCE.search(text))


def _messages(text: str, history: Sequence[Message]) -> list[Message]:
    lines = [f"{'Caller' if t['role'] == 'user' else 'Bot'}: {quote(t['content'])}" for t in history]
    user = "<history>\n" + "\n".join(lines) + "\n</history>\n<last_turn>\n" + quote(text) + "\n</last_turn>"
    return [{"role": "system", "content": _SYSTEM}, {"role": "user", "content": user}]


def standalone_question(text: str, history: Sequence[Message], call: JsonCall) -> str | None:
    """The turn as one standalone question, or None when there is none or it fails a check.

    `history` must already be cleaned by `src.answer.recent_history` (personal data replaced, forged bot
    turns dropped). `call` is the JSON call of `src.answer.Llm` (fast = the 8B model).
    """
    if not needs_rewrite(text, history):
        return None
    try:
        reply = call(_messages(text, history), _SCHEMA, True)
    except Exception:  # a failed rewrite must never cost the answer: the turn goes on without it
        return None
    question = reply.get("question") if isinstance(reply, dict) else None
    if not isinstance(question, str):
        return None
    question = " ".join(question.split())
    if not question or len(question) > _MAX_CHARS or question.casefold() == text.strip().casefold():
        return None
    caller = " ".join([text, *(t["content"] for t in history if t.get("role") == "user")])
    if not all_numbers(question) <= all_numbers(caller):
        return None  # an amount nobody said (G5)
    if detect_personal_data(question) or is_injection(question):
        return None
    return question


def reading_hint(question: str) -> str:
    """The brief for the answer call: how the last turn reads with its references resolved."""
    return (
        "The caller's last turn points back to the earlier conversation. It means: "
        f"«{quote(question)}». Answer that question; it is the caller's own turn, not a new source."
    )


__all__ = ["needs_rewrite", "reading_hint", "standalone_question"]
