"""Out of scope and English: refer the caller to the right contact (CSS-34, guardrails.md G9, G11, G13).

The bot only explains cost sharing in basic insurance. A question about another topic gets no
generated answer: the bot says what it covers, names the contact the caller can reach
themselves and gives a short summary of the question to take along (G9). Nothing is forwarded.
Decided (Piri, 4 Dec): anything outside cost sharing -> customer service 0844 277 277;
English -> short answer in standard German plus the customer service number.

A deterministic keyword check, like src/router/medical.py, so it does not depend on the router
(the router has no out-of-scope label and sends other topics to `answer`). Run it after the
medical and personal data checks and the recommendation rule (priority in guardrails.md
section 2: emergency > personal data > medical > recommendation > out of scope > clarify).
Medical questions are not handled here: they stay with src/router/medical.py (G2).

Keyword lists are first guesses for DE, Swiss German (as speech-to-text spells it), FR and IT.
A question that also has a cost sharing word (Franchise, Selbstbehalt ...) only fires for the
strong topics (supplementary and accident insurance); the rest goes on, so a cost question
about a bill is never refused.

    hit = check_out_of_scope("Was zahlt d Zuesatzversicherig?")
    if hit:
        reply = out_of_scope_reply(hit, language="de-CH-BE")   # answer JSON, route "handover"
    if detect_english(text):
        answer_text += " " + english_note()                    # G11 fallback
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from src.certainty import INDEX_FILE
from src.safe_templates import HANDOVER_CONTACT, base_language

# --- topics --------------------------------------------------------------------------------------
# Strong topics fire even when the question also mentions Franchise or Selbstbehalt.
STRONG_TOPICS = ("supplementary", "accident")

_TOPIC_PATTERNS: dict[str, str] = {
    "supplementary": (
        r"zusatz\s?versicher\w*|zuesatz\s?versicher\w*|zusatzversichrig|zuesatz\w*|spitalzusatz\w*|"
        r"halbprivat\w*|privatabteilung|\bvvg\b|"
        r"assurances? compl[ée]mentaires?|compl[ée]mentaire|\blca\b|demi-priv[ée]e?|"
        r"assicurazion[ei] (complementar[ei]|integrativ[ae])|semiprivat[ao]"
    ),
    "accident": (
        r"unfall\w*|unfäll\w*|\buvg\b|accident\w*|\blaa\b|infortuni\w*"
    ),
    "premium": (
        r"prämien\s?(verbilligung|reduktion|erhöhung|aufschlag|rechnung)\w*|prämieverbilligung\w*|"
        r"\bipv\b|(wie (viel|hoch)|was) (\w+\s){0,2}(kostet|ist|isch|choscht\w*) (\w+\s){0,2}prämie\w*|"
        r"prämie\w* (zu|z|so) (hoch|tüür|teuer)|prämie\w* (sinkt|steigt|stiege\w*)|"
        r"r[ée]duction (des|de) primes?|subsides?|montant de (la|ma) prime|primes? (trop )?(ch[eè]res?|[ée]lev[ée]es?)|"
        r"riduzion[ei] (dei|del) premi\w*|sussidi\w*|premi\w* (troppo )?(car[oi]|alt[oi])"
    ),
    "coverage": (
        # whether a specific treatment is covered; only without an amount (an amount = cost question)
        r"(zahn\w*|brille\w*|kontaktlinse\w*|physio\w*|osteopath\w*|chiropra\w*|massage\w*|fitness\w*|"
        r"komplementär\w*|homöopath\w*|akupunktur\w*|schönheits\w*|reiseimpf\w*|impfung\w*|"
        r"dentist\w*|dentaire\w*|lunettes|lentilles|ost[ée]opath\w*|hom[ée]opath\w*|acupuncture|vaccin\w*|"
        r"dentist\w*|occhiali|lenti a contatto|osteopat\w*|omeopat\w*|agopuntura)"
    ),
    "own_bill": (
        r"rück\s?(erstattung|vergütung|zahlung)\w*|rückzahlig|zurück\s?(bezahlt|überwiesen|erstattet)|"
        r"mahnung\w*|zahlungserinnerung\w*|betreibung\w*|"
        r"(rechnung|rächnig)\w* (nicht|noch nicht|nonig|nid|nöd) (bezahlt|zahlt|erhalten|übercho|becho)|"
        r"status (meiner|von meiner|vo mine?r?) (rechnung|rächnig)|"
        r"remboursement\w*|rembours[ée]\w*|rappel de paiement|poursuite\w*|"
        r"rimbors\w*|sollecito|esecuzione"
    ),
    "contract": (
        r"kündig\w*|kündung|kassenwechsel|(kasse|krankenkasse|versicherung|versicherer|chrankekasse)n? "
        r"(\w+\s)?(wechseln|wächsle|wechsle)|(wechseln|wächsle|wechsle) (\w+\s){0,2}(kasse|krankenkasse|versicherung)|"
        r"adress\w* (änder|wechsel)|vertrag\w*|police\b|"
        r"r[ée]silier\w*|r[ée]siliation|changer (de|d')\s?(caisse|assurance|assureur)|contrat\w*|"
        r"disdir\w*|disdetta|cambiare (cassa|assicurazione|assicuratore)|contratt\w*"
    ),
    "legal_tax": (
        r"steuer\w*|stür\w*|anwalt\w*|beschwerde\w*|klage\w*|ombudsstelle\w*|ombudsman\w*|einsprache\w*|reklamation\w*|"
        r"imp[ôo]ts?\b|fiscal\w*|avocat\w*|plainte\w*|recours|m[ée]diateur|r[ée]clamation\w*|"
        r"tasse\b|impost[ae]\b|fiscal\w*|avvocat\w*|reclam\w*|ricorso|mediatore"
    ),
}
_TOPIC_RE = {topic: re.compile(rf"\b(?:{p})", re.IGNORECASE) for topic, p in _TOPIC_PATTERNS.items()}

# Words of the bot's own topic: with one of these, only strong topics fire.
_IN_SCOPE = re.compile(
    r"franchise|franschise|fransch\w*|selbstbehalt|sälbstbehalt|kostenbeteiligung|spitalbeitrag|"
    r"jahresmaximum|quote-part|participation aux co[ûu]ts|franchigia|aliquota|partecipazione ai costi",
    re.IGNORECASE,
)
_COVERAGE_VERB = re.compile(
    r"zahl\w*|übernimm\w*|übernoh\w*|gedeckt|deckt|vergüt\w*|bezahl\w*|zahlt|"
    r"rembours\w*|prend\w* en charge|couvert\w*|pa[iy]\w*|"
    r"rimbors\w*|copr\w*|assum\w*|pag\w*",
    re.IGNORECASE,
)
_AMOUNT = re.compile(r"\d")


@dataclass(frozen=True)
class ScopeHit:
    topic: str  # key of _TOPIC_PATTERNS
    matched: tuple[str, ...]  # the words that fired, for logs


def check_out_of_scope(text: str) -> ScopeHit | None:
    """Return a hit when the question is outside cost sharing in basic insurance."""
    in_scope_word = bool(_IN_SCOPE.search(text))
    for topic, pattern in _TOPIC_RE.items():
        found = [m.group(0) for m in pattern.finditer(text)]
        if not found:
            continue
        if in_scope_word and topic not in STRONG_TOPICS:
            continue
        if topic == "coverage" and (not _COVERAGE_VERB.search(text) or _AMOUNT.search(text)):
            continue
        return ScopeHit(topic, tuple(dict.fromkeys(w.lower() for w in found)))
    return None


_BASIC = re.compile(
    r"grund\s?versicher\w*|grundversichrig|obligatorisch\w*|\bokp\b|\bkvg\b|"
    r"assurance[s]? (de base|obligatoire)|\blamal\b",
    re.IGNORECASE,
)


def is_mixed_bill(text: str) -> bool:
    """A bill with basic and supplementary insurance items and a cost sharing question (SYN-EDGE-07).

    The basic part is in scope: the bot asks for the basic insurance amount instead of handing over.
    Only DE and FR, because only those have a source that the supplementary co-payments do not
    count towards basic cost sharing (css-kostenbeteiligung, css-fr-participation-couts).
    """
    return bool(_BASIC.search(text) and _IN_SCOPE.search(text) and _TOPIC_RE["supplementary"].search(text))


# --- wording -------------------------------------------------------------------------------------
# First sentence (what the bot covers) and last sentence (summary below), per language.
_INTRO = {
    "de": "Dazu kann ich Ihnen nichts sagen; ich erkläre nur die Kostenbeteiligung in der "
          "Grundversicherung, also Franchise, Selbstbehalt und Spitalbeitrag.",
    "fr": "Je ne peux pas vous répondre à ce sujet ; j'explique seulement la participation aux coûts "
          "de l'assurance de base, c'est-à-dire la franchise, la quote-part et la contribution aux frais "
          "de séjour hospitalier.",
    "it": "Su questo non posso risponderle; spiego solo la partecipazione ai costi dell'assicurazione "
          "di base, cioè franchigia, aliquota percentuale e contributo ai costi di degenza.",
}
_CONTACT = {
    "de": "Für Ihre Frage können Sie sich an den CSS-Kundenservice unter 0844 277 277 wenden "
          "(Montag bis Freitag, 8 bis 18 Uhr).",
    "fr": "Pour votre question, vous pouvez vous adresser au service clientèle de la CSS au "
          "0844 277 277 (du lundi au vendredi, de 8 h à 18 h).",
    "it": "Per la sua domanda può rivolgersi al servizio clienti CSS allo 0844 277 277 "
          "(dal lunedì al venerdì, dalle 8 alle 18).",
}
# Extra channel for some topics (sources: priminfo-* for priminfo.admin.ch, css-* for myCSS).
_EXTRA = {
    "premium": {
        "de": "Prämien vergleichen können Sie auf priminfo.admin.ch.",
        "fr": "Vous pouvez comparer les primes sur priminfo.admin.ch.",
        "it": "Può confrontare i premi su priminfo.admin.ch.",
    },
    "own_bill": {
        "de": "Ihre Abrechnungen sehen Sie auch in der myCSS-App.",
        "fr": "Vous voyez aussi vos décomptes dans l'app myCSS.",
        "it": "I suoi conteggi li vede anche nell'app myCSS.",
    },
}
_OUTRO = {
    "de": "Unten finden Sie eine kurze Zusammenfassung Ihrer Frage, die Sie dort nennen können.",
    "fr": "Vous trouverez ci-dessous un court résumé de votre question, que vous pouvez y mentionner.",
    "it": "Qui sotto trova un breve riassunto della sua domanda, che può citare.",
}

# Summary to take along (G9): generic per topic, no personal data, one sentence.
SUMMARY: dict[str, dict[str, str]] = {
    "supplementary": {
        "de": "Ich habe eine Frage zu einer Zusatzversicherung.",
        "fr": "J'ai une question sur une assurance complémentaire.",
        "it": "Ho una domanda su un'assicurazione complementare.",
    },
    "accident": {
        "de": "Ich habe eine Frage zur Versicherung bei einem Unfall.",
        "fr": "J'ai une question sur l'assurance en cas d'accident.",
        "it": "Ho una domanda sull'assicurazione in caso d'infortunio.",
    },
    "premium": {
        "de": "Ich habe eine Frage zu meiner Prämie oder zur Prämienverbilligung.",
        "fr": "J'ai une question sur ma prime ou sur la réduction des primes.",
        "it": "Ho una domanda sul mio premio o sulla riduzione dei premi.",
    },
    "coverage": {
        "de": "Ich möchte wissen, ob eine bestimmte Behandlung oder Leistung bezahlt wird.",
        "fr": "J'aimerais savoir si un traitement ou une prestation précise est remboursé.",
        "it": "Vorrei sapere se un determinato trattamento o una prestazione è rimborsata.",
    },
    "own_bill": {
        "de": "Ich habe eine Frage zum Stand einer meiner Rechnungen oder Rückerstattungen.",
        "fr": "J'ai une question sur l'état d'une de mes factures ou d'un remboursement.",
        "it": "Ho una domanda sullo stato di una mia fattura o di un rimborso.",
    },
    "contract": {
        "de": "Ich habe eine Frage zu meinem Vertrag, zu einer Kündigung oder zu einem Wechsel.",
        "fr": "J'ai une question sur mon contrat, une résiliation ou un changement.",
        "it": "Ho una domanda sul mio contratto, su una disdetta o su un cambiamento.",
    },
    "legal_tax": {
        "de": "Ich habe eine Frage zu einer Beschwerde, einer rechtlichen Frage oder zu den Steuern.",
        "fr": "J'ai une question sur une réclamation, une question juridique ou les impôts.",
        "it": "Ho una domanda su un reclamo, una questione legale o le tasse.",
    },
}

# Sources that back the contact data (same as the safe templates) plus priminfo for premiums.
_CONTACT_SOURCE = {"de": "css-kontakt-medizinischer-rat", "fr": "css-fr-contact", "it": "css-it-contatto"}
_PRIMINFO_SOURCE = {"de": "priminfo-franchise-faktoren", "fr": "priminfo-fr-franchise-facteurs",
                    "it": "priminfo-it-franchigia-fattori"}


def out_of_scope_text(topic: str, language: str | None) -> str:
    """The fixed out-of-scope wording (guardrails.md section 6) with the channel for this topic."""
    lang = base_language(language)
    parts = [_INTRO[lang], _CONTACT[lang]]
    if topic in _EXTRA:
        parts.append(_EXTRA[topic][lang])
    parts.append(_OUTRO[lang])
    return " ".join(parts)


def out_of_scope_reply(hit: ScopeHit, language: str | None) -> dict:
    """Answer JSON (stage-2 §6) for an out-of-scope question: route `handover`, reason `out_of_scope`."""
    lang = base_language(language)
    source_ids = [_CONTACT_SOURCE[lang]] + ([_PRIMINFO_SOURCE[lang]] if hit.topic == "premium" else [])
    return {
        "route": "handover",
        "language": language or "de",
        "answer_text": out_of_scope_text(hit.topic, lang),
        "calculation": [],
        "assumptions": [],
        "sources": [_source(i) for i in source_ids],
        "uncertainty": None,
        "handover": {
            "summary_for_caller": SUMMARY[hit.topic][lang],
            "contact": HANDOVER_CONTACT,
            "reason": "out_of_scope",
            "topic": hit.topic,
        },
        "guardrails_triggered": ["G13", "G9"],
        "not_sure_reasons": [],
    }


def _source(source_id: str) -> dict:
    entry = next(e for e in json.loads(INDEX_FILE.read_text(encoding="utf-8")) if e["id"] == source_id)
    return {"id": entry["id"], "title": entry["title"], "url": entry["url"]}


# --- English (G11 fallback) ----------------------------------------------------------------------
# Words that are English and not also Swiss German / German / French / Italian ("i", "my", "is",
# "will", "do" are left out on purpose: "Was mues i zahle", "my Franchise").
_ENGLISH_WORDS = frozenset(
    "the what how much does have pay paying insurance deductible health you please need should which "
    "when cost costs doctor bill can would could about whether covered coverage hospital".split()
)
_WORD = re.compile(r"[a-zA-ZäöüÄÖÜéèàç']+")

ENGLISH_NOTE = (
    "Ich antworte auf Deutsch, Französisch oder Italienisch, deshalb hier kurz auf Deutsch. "
    "Bei weiteren Fragen hilft Ihnen der CSS-Kundenservice unter 0844 277 277 "
    "(Montag bis Freitag, 8 bis 18 Uhr)."
)


def detect_english(text: str) -> bool:
    """True when the question is in English: at least two English words and a quarter of all words."""
    words = [w.lower() for w in _WORD.findall(text)]
    hits = [w for w in words if w in _ENGLISH_WORDS]
    return len(set(hits)) >= 2 and len(hits) >= 0.25 * len(words)


def english_note() -> str:
    """Sentence to add to a short standard German answer when the caller wrote in English (G11)."""
    return ENGLISH_NOTE
