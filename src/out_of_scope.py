"""Out of scope and English: refer the caller to the right contact (CSS-34, guardrails.md G9, G11, G13).

The bot only explains cost sharing in basic insurance. A question about another topic gets no
generated answer: the bot says what it covers, names the contact the caller can reach
themselves and gives a short summary of the question to take along (G9). Nothing is forwarded.
Decided (Piri, 4 Dec): anything outside cost sharing -> customer service 0844 277 277.
English (CSS-77, 5 Dec): answered in English like DE/FR/IT; the referral cites the German sources.

A deterministic keyword check, like src/router/medical.py, so it does not depend on the router
(the router has no out-of-scope label and sends other topics to `answer`). Run it after the
medical and personal data checks and the recommendation rule (priority in guardrails.md
section 2: emergency > personal data > medical > recommendation > out of scope > clarify).
Medical questions are not handled here: they stay with src/router/medical.py (G2).

Keyword lists are first guesses for DE, Swiss German (as speech-to-text spells it), FR, IT and EN.
A question that also has a cost sharing word (Franchise, Selbstbehalt ...) only fires for the
strong topics (accident insurance); the rest goes on, so a cost question about a bill is never
refused. Supplementary insurance, premiums and contracts are answered since CSS-76 (ANSWERED_TOPICS).

    hit = check_out_of_scope("Was zahlt d Zuesatzversicherig?")
    if hit:
        reply = out_of_scope_reply(hit, language="de-CH-BE")   # answer JSON, route "handover"
    if detect_english(text):
        language = "en"                                        # CSS-77: answer in English
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from src.certainty import INDEX_FILE
from src.safe_templates import HANDOVER_CONTACT, base_language, source_language

# --- topics --------------------------------------------------------------------------------------
# Strong topics fire even when the question also mentions Franchise or Selbstbehalt.
STRONG_TOPICS = ("supplementary", "accident")
# Topics the bot answers itself since CSS-76 (Piri, 5 Dec, option C): the knowledge base has BAG
# sources on supplementary vs. basic insurance, premium reduction, insurance models and switching.
# Personal data and recommendations are still stopped earlier (G6, G1); a question without a
# source ends in the safe reply of src/certainty.py. The patterns stay for `is_mixed_bill` and logs.
ANSWERED_TOPICS = frozenset({"supplementary", "premium", "contract"})

# CSS-172: handing in a bill is done by the caller in myCSS or with customer service, never by the bot.
# Part of the own_bill topic; CSS-174: it also picks the "submit a bill" summary instead of "status of a bill".
_BILL_DE = r"\w*(?:rechnung|rächnig|rechnig|beleg|quittung)\w*"  # also Arztrechnung, Spitalrächnig (CSS-190)
_W = r"[\w'’]+\s"  # one word, also "doctor's", "l'hôpital"
_SUBMIT_BILL = (
    rf"{_BILL_DE} ({_W}){{0,3}}(ein\s?(reichen|gereicht|schicken|gschickt|sende)|zu\s?(schicken|senden)|"
    r"(ii|ih|i)\s?(reiche|greicht|schicke)|hoch\s?laden|rauf\s?laden|ufe\s?lade|uploaden|schicken|senden|"
    r"weiterleiten|übermitteln)|"
    rf"(einreichen|einschicken|ii?reiche|ihreiche|schicke|sende|reiche) ({_W}){{0,3}}{_BILL_DE}|"
    rf"(envoy\w*|soumettre|transmettre|d[ée]poser|faire parvenir|t[ée]l[ée]charger) ({_W}){{0,3}}(factures?|d[ée]comptes?|justificatifs?)\b|"
    rf"(invi\w*|mand\w*|sped\w*|inoltr\w*|presentar\w*|caric\w*) ({_W}){{0,3}}(fattur|ricevut)\w*|"
    rf"(submit|send( in)?|upload|hand in|file|mail) ({_W}){{0,3}}(bills?|invoices?|receipts?|claims?)\b"
)

_TOPIC_PATTERNS: dict[str, str] = {
    "supplementary": (
        r"zusatz\s?versicher\w*|zuesatz\s?versicher\w*|zusatzversichrig|zuesatz\w*|spitalzusatz\w*|"
        r"halbprivat\w*|privatabteilung|\bvvg\b|"
        r"assurances? compl[ée]mentaires?|compl[ée]mentaire|\blca\b|demi-priv[ée]e?|"
        r"assicurazion[ei] (complementar[ei]|integrativ[ae])|semiprivat[ao]|"
        r"supplementary (health )?insurance|complementary insurance|additional insurance|semi-private|private ward"
    ),
    "accident": (
        r"unfall\w*|unfäll\w*|\buvg\b|accident\w*|\blaa\b|infortuni\w*|injur(?:y|ies|ed) at work"
    ),
    "premium": (
        r"prämien\s?(verbilligung|reduktion|erhöhung|aufschlag|rechnung)\w*|prämieverbilligung\w*|"
        r"\bipv\b|(wie (viel|hoch)|was) (\w+\s){0,2}(kostet|ist|isch|choscht\w*) (\w+\s){0,2}prämie\w*|"
        r"prämie\w* (zu|z|so) (hoch|tüür|teuer)|prämie\w* (sinkt|steigt|stiege\w*)|"
        r"r[ée]duction (des|de) primes?|subsides?|montant de (la|ma) prime|primes? (trop )?(ch[eè]res?|[ée]lev[ée]es?)|"
        r"riduzion[ei] (dei|del) premi\w*|sussidi\w*|premi\w* (troppo )?(car[oi]|alt[oi])|"
        r"premium (reduction|subsid\w*|increase|discount)|(how (much|high)|what) (\w+\s){0,2}(is|are|costs?) (\w+\s){0,2}premiums?|"
        r"premiums? (is |are )?(too )?(high|expensive)|premiums? (go(es)? up|rise|rising)"
    ),
    "coverage": (
        # whether a specific treatment is covered; only without an amount (an amount = cost question)
        r"(zahn\w*|brille\w*|kontaktlinse\w*|physio\w*|osteopath\w*|chiropra\w*|massage\w*|fitness\w*|"
        r"komplementär\w*|homöopath\w*|akupunktur\w*|schönheits\w*|reiseimpf\w*|impfung\w*|"
        r"dentist\w*|dentaire\w*|lunettes|lentilles|ost[ée]opath\w*|hom[ée]opath\w*|acupuncture|vaccin\w*|"
        r"dentist\w*|occhiali|lenti a contatto|osteopat\w*|omeopat\w*|agopuntura|"
        r"dental|teeth|glasses|contact lenses|physiotherap\w*|massage\w*|gym|homeopath\w*|vaccinat\w*|cosmetic|"
        # CSS-147: a private or single room in hospital is a matter of the own supplementary contract
        r"einzelzimmer\w*|privatzimmer\w*|einerzimmer\w*|chambre (?:priv[ée]e|individuelle|à un lit)|"
        r"camera (?:privata|singola)|private room|single room)"
    ),
    "own_bill": (
        r"rück\s?(erstattung|vergütung|zahlung)\w*|rückzahlig|zurück\s?(bezahlt|überwiesen|erstattet)|"
        r"mahnung\w*|zahlungserinnerung\w*|betreibung\w*|"
        r"(rechnung|rächnig)\w* (nicht|noch nicht|nonig|nid|nöd) (bezahlt|zahlt|erhalten|übercho|becho)|"
        r"status (meiner|von meiner|vo mine?r?) (rechnung|rächnig)|"
        r"remboursement\w*|rembours[ée]\w*|rappel de paiement|poursuite\w*|"
        r"rimbors\w*|sollecito|esecuzione|"
        r"refund\w*|reimburse\w*|reminder|debt collection|status of my (bill|claim|invoice)|"
        r"(bill|invoice|claim) (has )?(not|still not) (been )?(paid|received)|"
        + _SUBMIT_BILL
    ),
    "contract": (
        r"kündig\w*|kündung|kassenwechsel|(kasse|krankenkasse|versicherung|versicherer|chrankekasse)n? "
        r"(\w+\s)?(wechseln|wächsle|wechsle)|(wechseln|wächsle|wechsle) (\w+\s){0,2}(kasse|krankenkasse|versicherung)|"
        r"adress\w* (änder|wechsel)|vertrag\w*|police\b|"
        r"r[ée]silier\w*|r[ée]siliation|changer (de|d')\s?(caisse|assurance|assureur)|contrat\w*|"
        r"disdir\w*|disdetta|cambiare (cassa|assicurazione|assicuratore)|contratt\w*|"
        r"cancel\w* (my )?(insurance|policy|contract)|switch(ing)? (my )?(insurer|insurance|health insurer)|"
        r"change (my )?(insurer|health insurer|address)|contract\w*|policy\b"
    ),
    "legal_tax": (
        r"steuer\w*|stür\w*|anwalt\w*|beschwerde\w*|klage\w*|ombudsstelle\w*|ombudsman\w*|einsprache\w*|reklamation\w*|"
        r"imp[ôo]ts?\b|fiscal\w*|avocat\w*|plainte\w*|recours|m[ée]diateur|r[ée]clamation\w*|"
        r"tasse\b|impost[ae]\b|fiscal\w*|avvocat\w*|reclam\w*|ricorso|mediatore|"
        r"tax(es)?\b|lawyer\w*|complain\w*|lawsuit|sue\b|appeal\w*"
    ),
}
_TOPIC_RE = {topic: re.compile(rf"\b(?:{p})", re.IGNORECASE) for topic, p in _TOPIC_PATTERNS.items()}
_SUBMIT_RE = re.compile(rf"\b(?:{_SUBMIT_BILL})", re.IGNORECASE)

# Words of the bot's own topic: with one of these, only strong topics fire.
_IN_SCOPE = re.compile(
    r"franchise|franschise|fransch\w*|selbstbehalt|sälbstbehalt|kostenbeteiligung|spitalbeitrag|"
    r"jahresmaximum|quote-part|participation aux co[ûu]ts|franchigia|aliquota|partecipazione ai costi|"
    r"deductible|co-?payment|co-?pay|coinsurance|cost sharing|cost-sharing",
    re.IGNORECASE,
)
_COVERAGE_VERB = re.compile(
    r"zahl\w*|übernimm\w*|übernoh\w*|gedeckt|deckt|vergüt\w*|bezahl\w*|zahlt|"
    r"rembours\w*|prend\w* en charge|couvert\w*|pa[iy]\w*|"
    r"rimbors\w*|copr\w*|assum\w*|pag\w*|cover\w*",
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
        if topic in ANSWERED_TOPICS:
            continue
        found = [m.group(0) for m in pattern.finditer(text)]
        if not found:
            continue
        if in_scope_word and topic not in STRONG_TOPICS:
            continue
        if topic == "coverage" and (not _COVERAGE_VERB.search(text) or _AMOUNT.search(text)):
            continue
        return ScopeHit(topic, tuple(dict.fromkeys(w.lower() for w in found)))
    return None


def mentions_bill_submission(text: str) -> bool:
    """The caller wants to hand in a bill ("Kann ich meine Rechnung einreichen?", CSS-172, CSS-174)."""
    return bool(_SUBMIT_RE.search(text))


def is_bill_submission(hit: ScopeHit) -> bool:
    """An own_bill hit where the caller wants to hand in a bill, not ask about one (CSS-174)."""
    return hit.topic == "own_bill" and any(mentions_bill_submission(word) for word in hit.matched)


_BASIC = re.compile(
    r"grund\s?versicher\w*|grundversichrig|obligatorisch\w*|\bokp\b|\bkvg\b|"
    r"assurance[s]? (de base|obligatoire)|\blamal\b|basic (health )?insurance|compulsory (health )?insurance|mandatory (health )?insurance",
    re.IGNORECASE,
)


def is_mixed_bill(text: str) -> bool:
    """A bill with basic and supplementary insurance items and a cost sharing question (SYN-EDGE-07).

    The basic part is in scope: the bot asks for the basic insurance amount instead of handing over.
    Only DE, FR and EN (citing the German source), because only those have a source that the supplementary co-payments do not
    count towards basic cost sharing (css-kostenbeteiligung, css-fr-participation-couts).
    """
    return bool(_BASIC.search(text) and _IN_SCOPE.search(text) and _TOPIC_RE["supplementary"].search(text))


# --- unrelated topics (5 Dec) --------------------------------------------------------------------
# Questions with nothing to do with health insurance ("Wie funktioniert ein for loop in Java?",
# weather, recipes) got no fixed reply before: the router sent them to `decline` or `answer` and the
# 70B wrote the no-recommendation text. Now they get one fixed sentence (template "unrelated") before
# the router, no model call. Fires only when no insurance or cost word is in the text, so a cost
# question is never refused. "Rezept" / "ricetta" alone is a prescription, so recipes need a food word.
_UNRELATED = re.compile(
    r"\b(?:"
    # programming
    r"java|javascript|python|typescript|c\+\+|c#|html|css-code|sql|php|kotlin|rust-code|"
    r"programmier\w*|programmieren|coding|source ?code|quellcode|compiler\w*|algorithm\w*|algorithmus|"
    r"for[- ]?loop|for[- ]?schleife|while[- ]?loop|schleife\w* (?:in|im)|boucle for|ciclo for|"
    r"variable\w* (?:in|im) (?:java|python)|funktion\w* in (?:java|python)|"
    # weather
    r"wetter\w*|wätter|weather|m[ée]t[ée]o|previsioni del tempo|regnet es|schneit es|"
    r"wird es (?:morgen|heute) (?:regnen|schneien|sonnig)|will it rain|il pleut|piove|"
    # recipes and cooking
    r"koch\s?rezept\w*|rezept\w* (?:für|fürs|zum) (?:\w+ ){0,2}(?:lasagne|pizza|pasta|kuchen|torte|suppe|"
    r"spaghetti|risotto|fondue|raclette|brot|cookies|guetzli|zopf|rösti|curry)|"
    r"recipe\w*|recette\w*|ricetta (?:per|della|di) (?:la |il |lo |una |un )?(?:lasagn|pizz|past|torta|risott|zupp)\w*|"
    r"(?:wie|how) (?:koche|backe|mache|cook|bake|make) (?:ich|i|man)? ?(?:\w+ ){0,2}"
    r"(?:lasagne|pizza|pasta|kuchen|cake|spaghetti|risotto|fondue|rösti|zopf)|"
    # other everyday topics
    r"fussball\w*|fußball\w*|football|soccer|eishockey|hauptstadt|capital of|witz erzählen|"
    r"erzähl (?:mir )?(?:einen|e) witz|tell me a joke|gedicht|poem|hausaufgabe\w*|homework"
    r")",
    re.IGNORECASE,
)
# Words of the bot's domain: with one of these the question goes the usual way (router, out of scope).
_DOMAIN = re.compile(
    r"versicher\w*|versichrig|kasse\w*|chrankekass\w*|prämie\w*|praemie\w*|rechnung\w*|rächnig\w*|"
    r"arzt\w*|ärzt\w*|dokter|spital\w*|kosten\w*|choscht\w*|zahl\w*|bezahl\w*|chf|franken|"
    r"assuran\w*|caisse|prime|primes|facture\w*|m[ée]decin|h[ôo]pital|co[ûu]ts?|pa[iy]\w*|"
    r"assicura\w*|cassa|premi[oi]?|fattur\w*|medic[oi]|ospedal\w*|costi?|"
    r"insur\w*|premium\w*|bill\w*|invoice\w*|doctor\w*|hospital\w*|costs?\b|"
    r"css|mycss|okp|kvg|lamal",
    re.IGNORECASE,
)


def is_unrelated(text: str) -> bool:
    """True for a question about a topic that has nothing to do with health insurance (5 Dec)."""
    return bool(_UNRELATED.search(text)) and not _IN_SCOPE.search(text) and not _DOMAIN.search(text)


# --- wording -------------------------------------------------------------------------------------
# First sentence (what the bot covers) and last sentence (summary below), per language.
_INTRO = {
    "de": "Dazu kann ich Ihnen nichts sagen; ich erkläre nur die Kostenbeteiligung in der "
          "Grundversicherung, also Franchise, Selbstbehalt und Spitalbeitrag.",
    # CSS-91: one neutral written Swiss German variant (polite "Si"), same numbers and channels as "de".
    "gsw": "Dezue chan ich Ihne nüt säge; ich erklär nur d Koschtebeteiligung i de "
           "Grundversicherig, also Franchise, Selbstbehalt und Spitalbiitrag.",
    "fr": "Je ne peux pas vous répondre à ce sujet ; j'explique seulement la participation aux coûts "
          "de l'assurance de base, c'est-à-dire la franchise, la quote-part et la contribution aux frais "
          "de séjour hospitalier.",
    "it": "Su questo non posso risponderle; spiego solo la partecipazione ai costi dell'assicurazione "
          "di base, cioè franchigia, aliquota percentuale e contributo ai costi di degenza.",
    "en": "I can't tell you anything about that; I only explain cost sharing in basic insurance, "
          "that is the deductible (Franchise), the co-payment (Selbstbehalt) and the hospital contribution.",
}
_CONTACT = {
    "de": "Für Ihre Frage können Sie sich an den CSS-Kundenservice unter 0844 277 277 wenden "
          "(Montag bis Freitag, 8 bis 18 Uhr).",
    "gsw": "Für Ihri Frag chönd Si sich a de CSS-Kundeservice under 0844 277 277 wände "
           "(Montag bis Freitag, 8 bis 18 Uhr).",
    "fr": "Pour votre question, vous pouvez vous adresser au service clientèle de la CSS au "
          "0844 277 277 (du lundi au vendredi, de 8 h à 18 h).",
    "it": "Per la sua domanda può rivolgersi al servizio clienti CSS allo 0844 277 277 "
          "(dal lunedì al venerdì, dalle 8 alle 18).",
    "en": "For your question, you can contact CSS customer service on 0844 277 277 "
          "(Monday to Friday, 8 am to 6 pm).",
}
# Extra channel for some topics (sources: priminfo-* for priminfo.admin.ch, css-* for myCSS).
_EXTRA = {
    "premium": {
        "de": "Prämien vergleichen können Sie auf priminfo.admin.ch.",
        "gsw": "Prämie vergliiche chönd Si uf priminfo.admin.ch.",
        "fr": "Vous pouvez comparer les primes sur priminfo.admin.ch.",
        "it": "Può confrontare i premi su priminfo.admin.ch.",
        "en": "You can compare premiums on priminfo.admin.ch.",
    },
    "own_bill": {
        "de": "Ihre Abrechnungen sehen Sie auch in der myCSS-App.",
        "gsw": "Ihri Abrächnige gseend Si au i de myCSS-App.",
        "fr": "Vous voyez aussi vos décomptes dans l'app myCSS.",
        "it": "I suoi conteggi li vede anche nell'app myCSS.",
        "en": "You can also see your statements in the myCSS app.",
    },
}
# CSS-174: handing in a bill. Sources: css-kontakt-medizinischer-rat ("in myCSS: Rechnungen einreichen"),
# css-fr-contact ("dans myCSS : transmettre des factures"), css-it-contatto ("in myCSS: inoltrare fatture").
_SUBMIT_EXTRA = {
    "de": "Rechnungen können Sie selbst in myCSS einreichen.",
    "gsw": "Rächnige chönd Si sälber i myCSS iireiche.",
    "fr": "Vous pouvez transmettre vous-même vos factures dans myCSS.",
    "it": "Può inoltrare lei stesso le fatture in myCSS.",
    "en": "You can submit bills yourself in myCSS.",
}
_OUTRO = {
    "de": "Unten finden Sie eine kurze Zusammenfassung Ihrer Frage, die Sie dort nennen können.",
    "gsw": "Une finded Si e churzi Zämefassig vo Ihrere Frag, wo Si dete chönd nänne.",
    "fr": "Vous trouverez ci-dessous un court résumé de votre question, que vous pouvez y mentionner.",
    "it": "Qui sotto trova un breve riassunto della sua domanda, che può citare.",
    "en": "Below you will find a short summary of your question that you can mention there.",
}

# Summary to take along (G9): generic per topic, no personal data, one sentence.
SUMMARY: dict[str, dict[str, str]] = {
    "supplementary": {
        "de": "Ich habe eine Frage zu einer Zusatzversicherung.",
        "fr": "J'ai une question sur une assurance complémentaire.",
        "it": "Ho una domanda su un'assicurazione complementare.",
        "en": "I have a question about a supplementary insurance.",
    },
    "accident": {
        "de": "Ich habe eine Frage zur Versicherung bei einem Unfall.",
        "fr": "J'ai une question sur l'assurance en cas d'accident.",
        "it": "Ho una domanda sull'assicurazione in caso d'infortunio.",
        "en": "I have a question about insurance in case of an accident.",
    },
    "premium": {
        "de": "Ich habe eine Frage zu meiner Prämie oder zur Prämienverbilligung.",
        "fr": "J'ai une question sur ma prime ou sur la réduction des primes.",
        "it": "Ho una domanda sul mio premio o sulla riduzione dei premi.",
        "en": "I have a question about my premium or about premium reduction.",
    },
    "coverage": {
        "de": "Ich möchte wissen, ob eine bestimmte Behandlung oder Leistung bezahlt wird.",
        "fr": "J'aimerais savoir si un traitement ou une prestation précise est remboursé.",
        "it": "Vorrei sapere se un determinato trattamento o una prestazione è rimborsata.",
        "en": "I would like to know whether a specific treatment or service is paid for.",
    },
    "own_bill": {
        "de": "Ich habe eine Frage zum Stand einer meiner Rechnungen oder Rückerstattungen.",
        "fr": "J'ai une question sur l'état d'une de mes factures ou d'un remboursement.",
        "it": "Ho una domanda sullo stato di una mia fattura o di un rimborso.",
        "en": "I have a question about the status of one of my bills or refunds.",
    },
    "contract": {
        "de": "Ich habe eine Frage zu meinem Vertrag, zu einer Kündigung oder zu einem Wechsel.",
        "fr": "J'ai une question sur mon contrat, une résiliation ou un changement.",
        "it": "Ho una domanda sul mio contratto, su una disdetta o su un cambiamento.",
        "en": "I have a question about my contract, a cancellation or a switch.",
    },
    "legal_tax": {
        "de": "Ich habe eine Frage zu einer Beschwerde, einer rechtlichen Frage oder zu den Steuern.",
        "fr": "J'ai une question sur une réclamation, une question juridique ou les impôts.",
        "it": "Ho una domanda su un reclamo, una questione legale o le tasse.",
        "en": "I have a question about a complaint, a legal matter or taxes.",
    },
}
# CSS-174: the summary when the caller wants to hand in a bill (topic own_bill), not ask about its status.
SUBMIT_SUMMARY: dict[str, str] = {
    "de": "Ich möchte eine Rechnung einreichen.",
    "fr": "J'aimerais transmettre une facture.",
    "it": "Vorrei inoltrare una fattura.",
    "en": "I would like to submit a bill.",
}

# Sources that back the contact data (same as the safe templates) plus priminfo for premiums.
_CONTACT_SOURCE = {"de": "css-kontakt-medizinischer-rat", "fr": "css-fr-contact", "it": "css-it-contatto"}
_PRIMINFO_SOURCE = {"de": "priminfo-franchise-faktoren", "fr": "priminfo-fr-franchise-facteurs",
                    "it": "priminfo-it-franchigia-fattori"}


def out_of_scope_text(topic: str, language: str | None, dialect: bool = False, submit: bool = False) -> str:
    """The fixed out-of-scope wording (guardrails.md section 6) with the channel for this topic.

    `dialect=True` (the caller writes Swiss German, src/dialect.py) gives the Swiss German text for
    German (CSS-91). SUMMARY stays standard German: customer service staff reads it.
    `submit=True` (CSS-174, an own_bill hit for handing in a bill) names myCSS as the place to hand it in."""
    lang = base_language(language)
    if dialect and lang == "de":
        lang = "gsw"
    parts = [_INTRO[lang], _CONTACT[lang]]
    if submit:  # CSS-174: handing in a bill names myCSS as the place to do it
        parts.append(_SUBMIT_EXTRA[lang])
    elif topic in _EXTRA:
        parts.append(_EXTRA[topic][lang])
    parts.append(_OUTRO[lang])
    return " ".join(parts)


def out_of_scope_reply(hit: ScopeHit, language: str | None, dialect: bool = False) -> dict:
    """Answer JSON (stage-2 §6) for an out-of-scope question: route `handover`, reason `out_of_scope`."""
    lang = base_language(language)
    src = source_language(lang)
    source_ids = [_CONTACT_SOURCE[src]] + ([_PRIMINFO_SOURCE[src]] if hit.topic == "premium" else [])
    submit = is_bill_submission(hit)
    return {
        "route": "handover",
        "language": language or "de",
        "answer_text": out_of_scope_text(hit.topic, lang, dialect, submit),
        "calculation": [],
        "assumptions": [],
        "sources": [_source(i) for i in source_ids],
        "uncertainty": None,
        "handover": {
            "summary_for_caller": SUBMIT_SUMMARY[lang] if submit else SUMMARY[hit.topic][lang],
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


# --- English (CSS-77) ----------------------------------------------------------------------------
# Words that are English and not also Swiss German / German / French / Italian ("i", "my", "is",
# "will", "do" are left out on purpose: "Was mues i zahle", "my Franchise").
_ENGLISH_WORDS = frozenset(
    "the what how much does have pay paying insurance deductible health you please need should which "
    "when cost costs doctor bill can would could about whether covered coverage hospital "
    "co-payment copayment already this year and not with this that are it of to for your daughter son child "
    "children kid breathing fever pain should i'm i've there they".split()
)
_WORD = re.compile(r"[a-zA-ZäöüÄÖÜéèàç']+")

# No longer added to answers since CSS-77 (English is answered in English); kept for old eval runs.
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
