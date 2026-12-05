"""Deterministic pre-check for recommendation requests (G1): runs before the router model.

Fires when ALL three hold in one text: a recommendation word ("lohnt sich", "besser", "soll ich",
"vaut la peine", "ai-je intérêt", "conviene"), a choice object (Franchise, model, insurer) and a
first-person marker (the question is about the caller's own situation). A general question
("Wie funktioniert eine höhere Franchise?") has no recommendation word and goes on to the model.

A hit gives label `decline`; the wording of the reply is not decided here (flow: factors and next
step, guardrails.md G1). Word lists are first guesses for DE, Swiss German, FR, IT, EN: extend them and
add a positive and a negative test in tests/test_router_recommendation.py.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_RECOMMEND = re.compile(
    r"\b(?:lohn\w*|besser\w*|sinnvoll\w*|rentier\w*|auszahl\w*|zahlt sich|zahlt sech|empfehl\w*|empfähl\w*|"
    r"soll(?:te)?\s+ich|söll(?:te)?\s+ich|söll\s+i|sollte\s+man|würd\w*\s+(?:sie|ihr|du|dir|mir)|"
    r"was würde\w*|ratsam|günstiger|günschtiger|vorteil\w*|interessant\w*|geeignet|"
    r"vaut[- ]elle la peine|ça vaut la peine|vaut la peine|ai-je int[ée]r[êe]t|ais-je int[ée]r[êe]t|"
    r"devrais-je|dois-je (?:prendre|choisir|augmenter|garder|changer|passer)|recommand\w*|conseill\w*|"
    r"meilleur\w*|avantageu\w*|plus cher|moins cher|"
    r"conviene|vale la pena|dovrei|consigli\w*|raccomand\w*|meglio|migliore|"
    r"worth\s+it|pay\s+off|pays\s+off|should\s+i|would\s+you|recommend\w*|advis\w*|better|best|cheaper|"
    r"makes?\s+sense|good\s+idea|suit\w*)\b",
    re.IGNORECASE,
)
_CHOICE = re.compile(
    r"\b(?:franchise\w*|franchigia|hausarzt\w*|telmed|hmo|modell\w*|krankenkasse\w*|chrankekasse\w*|kasse\b|"
    r"versicherer|versicherungsmodell|helsana|css|concordia|sanitas|swica|groupe mutuel|caisse\w*|"
    r"assicurazione|cassa malati|mod[èe]le|modello|médecin de famille|"
    r"deductibles?|model|insurer|insurance\s+company|health\s+insurance|family\s+doctor|gp)\b",
    re.IGNORECASE,
)
_OWN = re.compile(
    r"\b(?:ich|mich|mir|mein\w*|i|mi|mis|bi|han|je|j'|me|m'|moi|mon|ma|mes|io|mio|mia|miei|my|i'm|i've)\b|\bj'\w+|\bm'\w+",
    re.IGNORECASE,
)
# "besser verstehen" etc. is not a recommendation request; neither is a caller who says they want
# no recommendation ("ohne Empfehlung", "sans recommandation") and only asks for a calculation.
_NOT = re.compile(
    r"besser (?:verstehen|erklär\w*)|mieux comprendre|capire meglio|"
    r"(?:ohne|keine|kei)\s+empfehlung\w*|sans (?:aucune )?recommandation|senza (?:alcuna )?raccomandazione|"
    r"understand\s+(?:it\s+)?better|explain\s+(?:it\s+)?better|(?:without|no)\s+(?:a\s+)?recommendation",
    re.IGNORECASE,
)


# CSS-126 K10: "Kann ich sparen?" asks for savings tips about the caller's own choices (Franchise, model,
# insurer): the decline/factors form, not a list of tips. Without a number only ("Wie viel spare ich mit
# 2500?" is a calculation).
_SAVE = re.compile(
    r"\b(?:kann|chan|cha|könnte|chönnt|wie)\s+(?:ich|i|man)\s+(?:\w+\s+){0,4}?(?:sparen|spare|spare)\b|"
    r"\bwie\s+spar\w*\s+(?:ich|i|man)\b|\bspartipp\w*|"
    r"\b(?:comment|puis-je|est-ce que je peux|je peux)\s+(?:\w+\s+){0,3}?économiser\b|"
    r"\b(?:come|posso)\s+(?:\w+\s+){0,3}?risparmiare\b|"
    r"\b(?:how\s+can\s+i|can\s+i)\s+(?:\w+\s+){0,3}?save\b",
    re.IGNORECASE,
)


# CSS-103 (A26): "Brauche ich eine Zusatzversicherung?" asks whether to buy a product: a recommendation
# request without a recommendation word. Only for supplementary insurance, so "Brauche ich einen Beleg?" stays.
_NEED = re.compile(
    r"\b(?:brauch\w*|bruu?ch\w*|benötig\w*)\s+(?:ich|i)\b.{0,15}\b(?:zusatz\w*|zuesatz\w*|halbprivat\w*|"
    r"privatversicher\w*|spitalzusatz\w*)|"
    r"\bai-je besoin d'une?\b.{0,30}\b(?:compl[ée]mentaire|semi-priv\w*|priv[ée]e)|"
    r"\bho bisogno di\b.{0,30}\b(?:complementare|semiprivat\w*|privat\w*)|"
    r"\bdo i (?:really )?need\b.{0,30}\b(?:supplementary|additional|private|semi-private)\b",
    re.IGNORECASE | re.S,
)


@dataclass(frozen=True)
class RecommendationCheck:
    matched: tuple[str, ...]


def check_recommendation(text: str) -> RecommendationCheck | None:
    cleaned = _NOT.sub(" ", text)
    if need := _NEED.search(cleaned):
        return RecommendationCheck((need.group(0).lower(),))
    rec = [m.group(0).lower() for m in _RECOMMEND.finditer(cleaned)]
    choice = [m.group(0).lower() for m in _CHOICE.finditer(cleaned)]
    if rec and choice and _OWN.search(cleaned):
        return RecommendationCheck(tuple(dict.fromkeys(rec + choice)))
    if (save := _SAVE.search(cleaned)) and not re.search(r"\d", cleaned):
        return RecommendationCheck((save.group(0).lower(),))
    return None


# CSS-166 (A37): "Wird mini Prämie billiger, wenn i en Sälbschtbehalt ha, oder nur mit dr Franchise?" asks how
# the premium works (only the Franchise and the model change it, CSS-134), not what to choose. The 8B router
# sometimes says `decline`; core.route() turns that into `answer` when this holds.
_PREMIUM = re.compile(r"\b(?:pr[äa]emie\w*|pr[äa]mi\w*|primes?\b|premi[oa]\w*|premiums?)", re.I)
_COST_SHARE = re.compile(
    r"selbstbehalt\w*|s[äa]e?lbs?ch?tbeha\w*|säubstbehaut|franchise\w*|franchigia|quote-part|aliquota|"
    r"co-?payment|deductible", re.I)
_CHEAPER = re.compile(
    r"\b(?:billiger|biliger|billiger|günstiger|günschtiger|tiefer|niedriger|weniger|teurer|sinkt|senkt|"
    r"moins ch[eè]re?|baisse|diminue|più bass[ao]|meno car[ao]|diminuisce|cheaper|lower|go(?:es)? down)\b", re.I)
_OWN_CHOICE = re.compile(
    r"\b(?:lohn\w*|soll(?:te)?\s+ich|söll\w*\s+i\w*|empfehl\w*|empfähl\w*|sinnvoll\w*|besser\w*|rentier\w*|"
    r"vaut la peine|devrais-je|recommand\w*|conseill\w*|conviene|vale la pena|dovrei|consigli\w*|"
    r"worth|should\s+i|recommend\w*|better|best)\b", re.I)


def is_premium_question(text: str) -> bool:
    """A general question whether the premium changes with the Selbstbehalt or the Franchise (CSS-166)."""
    return (bool(_PREMIUM.search(text)) and bool(_COST_SHARE.search(text)) and bool(_CHEAPER.search(text))
            and not _OWN_CHOICE.search(text) and check_recommendation(text) is None)
