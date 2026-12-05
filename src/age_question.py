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

# "Of my parents" / "with my parents": the caller's own policy, not costs for the parents ("für meine Eltern").
_OWN_PARENTS = (r"(?:bei|von|vo|ohne|meiner|miner|mine[rn]?|vom|de\s+mes|chez\s+mes|sans\s+mes|des|dei\s+miei|"
                r"di\s+miei|dai\s+miei|senza\s+i\s+miei|my|from\s+my|with\s+my)\s+(?:\w+\s+)?"
                r"(?:eltern|eltere|elteren|parents|genitori)")
# The age asked about, in the four languages and Swiss German. Numbers only as ages (18, 19, 25: the age limits of
# the sources), never as amounts.
_AGE = re.compile(
    r"\bwie\s+alt\b|\bwi\s+alt\b|\bab\s+welche[mn]?\s+alter|\bwelche[mn]?\s+alter|"
    r"\bab\s+w[eä]ll?e[mn]?\s+alter|\bw[eä]ll?e[mn]?\s+alter|\bwas\s+f[üu]r\s+(?:es|e|ein(?:em)?)\s+alter|"
    r"\balter\b.{0,40}\b(?:muss|mues|muess|kann|cha|chan|darf|söll)|"
    r"\bvollj[äa]hrig\w*|\bmündig\w*|\bvolljährigkeit|"
    r"\b(?:ab|mit|bis)\s+(?:18|19|25)i?\b|\b(?:18|19|25)\.?\s*(?:jahre?n?|jöhrig|järig|jährig|lebensjahr|altersjahr)\b|"
    r"\b(?:werde|wird|werden|wirsch|wirst|bin|bi)\s+(?:i\s+|ich\s+)?(?:18|19|25)i?\b|"
    r"\b(?:18|19|25)i?\s+(?:werde|wird|werden|wirsch|wirst|wirde)\b|"
    r"\b(?:(?:ab|bis)\s+)?(?:wann|wenn)\b(?=.*" + _OWN_PARENTS + r")|"
    r"\b[àa]\s+partir\s+de\s+quel\s+[âa]ge|\bquel\s+[âa]ge|\bd[èe]s\s+quel\s+[âa]ge|\bmajeur\w*|\bmajorit[ée]|"
    r"\b(?:18|19|25)\s*ans\b|\bquand\b(?=.*" + _OWN_PARENTS + r")|"
    r"\b(?:a|da)\s+che\s+et[àa]|\bda\s+quale\s+et[àa]|\bquale\s+et[àa]|\bquanti\s+anni|\bmaggiorenn\w*|"
    r"\b(?:18|19|25)\s*anni\b|\bquando\b(?=.*" + _OWN_PARENTS + r")|"
    r"\bhow\s+old\b|\b(?:at|from)\s+what\s+age|\bwhat\s+age\b|\bwhich\s+age\b|\bof\s+age\b|\bage\s+of\s+majority|"
    r"\bturn(?:s|ing)?\s+(?:18|19|25)\b|\b(?:18|19|25)\s*(?:years?\s*old|yo)\b|\bwhen\b(?=.*" + _OWN_PARENTS + r")",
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
# Taking over the parents' insurance, without an age word (Mac re-test of PR 364: "Kann ich die Police meiner Eltern
# auf meinen Namen umschreiben lassen?" said the policy cannot be transferred and pointed to "a insurer of your
# choice"). The same rules answer it: the caller is already insured and pays and manages it themselves from 18.
_TAKE_OVER = re.compile(
    r"\b(?:übernehm\w*|übernäh\w*|umschreib\w*|überschreib\w*|auf\s+(?:meinen|mine[nm]?|mich)\b|"
    r"reprendre|transf[ée]r\w*|à\s+mon\s+nom|prendere\s+in\s+carico|intestar\w*|a\s+mio\s+nome|"
    r"take\s+over|transfer\w*|(?:my\s+own|in\s+my)\s+name)",
    re.I,
)
_PARENTS = re.compile(_OWN_PARENTS + r"|\bparents'", re.I)
# A bill, "how much" or an amount in words besides the age: a cost question ("Ich bin 19 Jahre alt und habe eine
# Arztrechnung bekommen. Wie viel Franchise muss ich zahlen?"), left to the router and the amounts question.
_COST = re.compile(
    r"\d|rechn|rächn|facture|fattura|\bbill|invoice|wie\s?vie?ll?|wivill|combien|quanto|how\s+much|"
    r"hundert|tausend|tuusig|tusig|cent\b|cents\b|mille|\bmila\b|hundred|thousand",
    re.I,
)


def is_age_question(text: str | None) -> bool:
    """True for a question about the age from which a caller manages their own basic insurance or pays the adult
    cost sharing, without an amount to calculate ("Ab welchem Alter kann ich die Versicherung meiner Eltern
    übernehmen?", "À partir de quel âge ...", "How old do I have to be ...")."""
    text = text or ""
    take_over = bool(_TAKE_OVER.search(text) and _PARENTS.search(text))
    if not (_AGE.search(text) or take_over) or not _INSURANCE.search(text):
        return False
    # Ages are not amounts: what is left after the age phrases must hold no number, bill or "how much".
    return not _COST.search(_AGE.sub(" ", text))


__all__ = ["is_age_question"]
