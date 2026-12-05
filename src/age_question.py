"""Age questions: from what age a caller manages their own basic insurance (CSS-150 follow-up, 5 Dec).

Alperen's widget test, 5 Dec, asked one question three ways and got three wrong replies:

1. "Wie alt muss ich sein, um meine Versicherung von meinen Eltern auf mich übernehmen zu können?": the 70B found
   no source for "taking over the policy" and handed over (no_source), although the age rules are in the sources.
2. "Wie alt muss ich sein, um die Versicherungen meiner Eltern auf mich übernehmen zu können?": the 8B router
   abstained, "nicht sicher verstanden".
3. "Ab welchem Alter kann ich die Versicherung meiner Eltern übernehmen?": the 8B said `clarify` (91 %), and every
   router `clarify` without an input rule got the amounts question ("Wie hoch ist Ihre Franchise ...").

The question has an answer with sources: of age at 18 (ZGB Art. 14), who owes the child's cost sharing until then
(KVG Art. 64 Abs. 1bis), no ordinary Franchise and at most CHF 350 Selbstbehalt up to the completed 18th year, the
adult rules after that. Moving the contract to one's own name is the insurer's job: the customer service is the
next step. So an age question is never `clarify`: the router's `clarify` or abstain becomes `answer`, the answer
gets a brief with these rules and the pages that hold them.

A question with an amount besides the age ("Ich bin 18, Rechnung 800, was zahle ich?") is a cost question and is
left to the router.
"""

from __future__ import annotations

import re

# The age asked about, in the four languages and Swiss German. Numbers only as ages (18, 19, 25: the age limits of
# the sources), never as amounts.
_AGE = re.compile(
    r"\bwie\s+alt\b|\bwi\s+alt\b|\bab\s+wann\b|\bab\s+welche[mn]?\s+alter|\bwelche[mn]?\s+alter|"
    r"\bab\s+w[eä]ll?e[mn]?\s+alter|\bw[eä]ll?e[mn]?\s+alter|\bwas\s+f[üu]r\s+(?:es|e|ein(?:em)?)\s+alter|"
    r"\balter\b.{0,40}\b(?:muss|mues|muess|kann|cha|chan|darf|söll)|"
    r"\bvollj[äa]hrig\w*|\bmündig\w*|\bvolljährigkeit|"
    r"\b(?:ab|mit|bis)\s+(?:18|19|25)\b|\b(?:18|19|25)\.?\s*(?:jahre?n?|jöhrig|järig|jährig|lebensjahr|altersjahr)\b|"
    r"\b[àa]\s+partir\s+de\s+quel\s+[âa]ge|\bquel\s+[âa]ge|\bd[èe]s\s+quel\s+[âa]ge|\bmajeur\w*|\bmajorit[ée]|"
    r"\b(?:18|19|25)\s*ans\b|"
    r"\b(?:a|da)\s+che\s+et[àa]|\bda\s+quale\s+et[àa]|\bquale\s+et[àa]|\bquanti\s+anni|\bmaggiorenn\w*|"
    r"\b(?:18|19|25)\s*anni\b|"
    r"\bhow\s+old\b|\b(?:at|from)\s+what\s+age|\bwhat\s+age\b|\bwhich\s+age\b|\bof\s+age\b|\bage\s+of\s+majority|"
    r"\bturn(?:s|ing)?\s+(?:18|19|25)\b|\b(?:18|19|25)\s*(?:years?\s*old|yo)\b",
    re.I,
)
# The insurance or the parents: an age question about something else ("Wie alt muss mein Arzt sein?") is not ours.
_INSURANCE = re.compile(
    r"versicher|versichrig|krankenkass|krankekass|chrankekass|\bkasse\b|\bkassa\b|police|vertrag|franchise|"
    r"s[äe]lb\w{0,4}b\w{0,2}halt|kostenbeteiligung|eltern|eltere|öltere|elteren|"
    r"assuran|caisse|quote-part|participation|parents|contrat|"
    r"assicura|cassa\s+malati|franchigia|aliquota|genitori|contratto|polizza|"
    r"insur|policy|deductible|co-?pay|parents?'?",
    re.I,
)
# "Ab wann" alone ("Ab wann zahle ich Selbstbehalt?") asks about the Franchise, not about an age.
_AGE_WORD = re.compile(r"\balt\b|\balter\b|\bage\b|âge|età|\banni\b|\bans\b|järig|jöhrig|jährig|vollj|mündig|majeur|"
                       r"majorit|maggiorenn|\bold\b|\bturn|eltern|eltere|parents|genitori", re.I)
_AMOUNT = re.compile(r"\d")


def is_age_question(text: str | None) -> bool:
    """True for a question about the age from which a caller manages their own basic insurance or pays the adult
    cost sharing, without an amount to calculate ("Ab welchem Alter kann ich die Versicherung meiner Eltern
    übernehmen?", "À partir de quel âge ...", "How old do I have to be ...")."""
    text = text or ""
    match = _AGE.search(text)
    if not match or not _INSURANCE.search(text):
        return False
    if match.group().lower().startswith("ab wann") and not _AGE_WORD.search(text):
        return False
    # Ages are not amounts: what is left after the age phrases must hold no number.
    return not _AMOUNT.search(_AGE.sub(" ", text))


__all__ = ["is_age_question"]
