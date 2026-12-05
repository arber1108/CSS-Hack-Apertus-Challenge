"""Fixed wording the bot uses instead of a generated answer (docs/guardrails.md section 6).

These texts are the "no answer" of CSS-33: when the bot is not sure, it says one of these
verbatim instead of letting Apertus guess. They are also the fallback of the post-checks
(CSS-44) after the second failed attempt.

Rules for every template: no amount, no rule of cost sharing (so nothing that can be wrong),
only contact data that is backed by a source in src/knowledge/ (checked in
tests/test_safe_templates.py). Swiss German callers (src/dialect.py) get one neutral written Swiss
German variant, polite form "Si" (CSS-89, decision in CSS-61; per region texts are a later step);
`template(kind, lang)` without `dialect=True` keeps standard German. HANDOVER_SUMMARY and
UPSET_SUMMARY stay standard German on purpose: customer service staff reads them.
English gets its own text (CSS-77, 5 Dec; until then English got standard German). Phone numbers
and sources are the same as in German: there are no English sources, so English cites the German ones.

    from src.safe_templates import template
    text = template("handover", "fr")
"""

from __future__ import annotations

# Sources that back the contact data in the templates (customer service, telemedicine, Kids Line).
CONTACT_SOURCES = ("css-kontakt-medizinischer-rat", "css-fr-contact", "css-it-contatto")

TEMPLATES: dict[str, dict[str, str]] = {
    # G9 / G3: not sure, no source, post-check failed twice, fact check disagrees.
    "handover": {
        "de": (
            "Das kann ich Ihnen leider nicht verlässlich beantworten. Am besten klären Sie das "
            "direkt mit dem CSS-Kundenservice unter 0844 277 277 (Montag bis Freitag, 8 bis 18 Uhr) "
            "oder in der myCSS-App. Unten finden Sie eine kurze Zusammenfassung Ihrer Frage für "
            "dieses Gespräch. Ich erkläre Ihnen aber gerne, wie Franchise und Selbstbehalt "
            "grundsätzlich funktionieren."
        ),
        "gsw": (
            "Das chan ich Ihne leider nöd zueverlässig beantworte. Am beschte kläred Si das diräkt "
            "mit em CSS-Kundeservice under 0844 277 277 (Montag bis Freitag, 8 bis 18 Uhr) oder i "
            "de myCSS-App. Une finded Si e churzi Zämefassig vo Ihrere Frag für das Gspräch. Ich "
            "erklär Ihne aber gern, wie Franchise und Selbstbehalt grundsätzlich funktioniered."
        ),
        "fr": (
            "Je ne peux malheureusement pas vous répondre de manière fiable. Le mieux est de vous "
            "adresser directement au service clientèle de la CSS au 0844 277 277 (du lundi au "
            "vendredi, de 8 h à 18 h) ou dans l'app myCSS. Je vous explique volontiers comment "
            "fonctionnent la franchise et la quote-part."
        ),
        "it": (
            "Purtroppo non posso rispondere in modo affidabile. È meglio rivolgersi direttamente al "
            "servizio clienti CSS allo 0844 277 277 (dal lunedì al venerdì, dalle 8 alle 18) o "
            "nell'app myCSS. Le spiego volentieri come funzionano la franchigia e l'aliquota percentuale."
        ),
        "en": (
            "I'm afraid I can't answer that reliably. It is best to clarify this directly with CSS "
            "customer service on 0844 277 277 (Monday to Friday, 8 am to 6 pm) or in the myCSS app. "
            "Below you will find a short summary of your question for that conversation. I'm happy to "
            "explain how the deductible (Franchise) and the co-payment (Selbstbehalt) work in general."
        ),
    },
    # G10: the router is not sure what the caller wants (abstain). Decided 4 Dec (CSS-33).
    "clarify_unclear": {
        "de": (
            "Ich habe Ihre Frage nicht sicher verstanden. Können Sie sie bitte nochmals in einem "
            "Satz sagen, zum Beispiel: Wie viel zahle ich bei einer Arztrechnung selbst?"
        ),
        "gsw": (
            "Ich han Ihri Frag nöd sicher verstande. Chönd Si sie bitte nomal i eim Satz säge, "
            "zum Biispiel: Wie vill zahl ich bi ere Arzträchnig sälber?"
        ),
        "fr": (
            "Je n'ai pas bien compris votre question. Pouvez-vous la reformuler en une phrase, "
            "par exemple : combien est-ce que je paie moi-même pour une facture de médecin ?"
        ),
        "it": (
            "Non ho capito bene la sua domanda. Può riformularla in una frase, per esempio: "
            "quanto pago io per una fattura del medico?"
        ),
        "en": (
            "I did not quite understand your question. Could you please say it again in one sentence, "
            "for example: How much do I pay myself for a doctor's bill?"
        ),
    },
    # G10: calculator inputs missing or invalid (wording from guardrails.md G10).
    "clarify_amounts": {
        "de": (
            "Damit ich das ausrechnen kann: Wie hoch ist Ihre Franchise, und wie viel davon ist "
            "dieses Jahr schon angerechnet? Ich kann Ihnen sonst auch ein allgemeines Beispiel zeigen."
        ),
        "gsw": (
            "Damit ich das cha usrächne: Wie höch isch Ihri Franchise, und wie vill devo isch "
            "das Jahr scho aagrächnet? Ich cha Ihne susch au es allgemeins Biispiel zeige."
        ),
        "fr": (
            "Pour que je puisse faire le calcul : quel est le montant de votre franchise, et combien "
            "en avez-vous déjà payé cette année ? Sinon, je peux aussi vous montrer un exemple général."
        ),
        "it": (
            "Per poter fare il calcolo: a quanto ammonta la sua franchigia e quanto ne ha già pagato "
            "quest'anno? Altrimenti posso mostrarle anche un esempio generale."
        ),
        "en": (
            "So that I can calculate it: how high is your deductible (Franchise), and how much of it has "
            "already been counted this year? Otherwise I can also show you a general example."
        ),
    },
    # SYN-EDGE-07: bill with basic and supplementary items. DE/FR only (sourced in css-kostenbeteiligung,
    # css-fr-participation-couts); IT stays with the out-of-scope handover.
    "clarify_mixed_bill": {
        "de": (
            "Franchise und Selbstbehalt gelten nur für die Leistungen aus der Grundversicherung; die "
            "Selbstbehalte der Zusatzversicherung stehen in Ihrem Vertrag und zählen nicht dazu. Wie hoch ist "
            "der Betrag aus der Grundversicherung auf Ihrer Rechnung, wie hoch ist Ihre Franchise und wie viel "
            "davon ist dieses Jahr schon angerechnet? Zur Zusatzversicherung hilft Ihnen der CSS-Kundenservice "
            "unter 0844 277 277."
        ),
        "gsw": (
            "Franchise und Selbstbehalt gälted nur für d Leistige us de Grundversicherig; d "
            "Selbstbehält vo de Zuesatzversicherig staht i Ihrem Vertrag und zelled nöd dezue. Wie höch isch "
            "de Betrag us de Grundversicherig uf Ihrere Rächnig, wie höch isch Ihri Franchise und wie vill "
            "devo isch das Jahr scho aagrächnet? Zur Zuesatzversicherig hilft Ihne de CSS-Kundeservice "
            "under 0844 277 277."
        ),
        "fr": (
            "La franchise et la quote-part ne concernent que les prestations de l'assurance de base ; la "
            "participation aux coûts des assurances complémentaires figure dans votre contrat et n'en fait pas "
            "partie. Quel est le montant de l'assurance de base sur votre facture, quel est le montant de votre "
            "franchise et combien en avez-vous déjà payé cette année ? Pour l'assurance complémentaire, le "
            "service clientèle de la CSS vous aide au 0844 277 277."
        ),
        # Not used yet: no IT source (src.answer keeps the out-of-scope handover for IT).
        "it": (
            "La franchigia e l'aliquota percentuale valgono solo per le prestazioni dell'assicurazione di base. "
            "Quanto ammonta l'importo dell'assicurazione di base sulla sua fattura, a quanto ammonta la sua "
            "franchigia e quanto ne ha già pagato quest'anno? Per l'assicurazione complementare la aiuta il "
            "servizio clienti della CSS al numero 0844 277 277."
        ),
        "en": (
            "The deductible (Franchise) and the co-payment (Selbstbehalt) only apply to services of basic "
            "insurance; the co-payments of supplementary insurance are set in your contract and do not count. "
            "How high is the basic insurance amount on your bill, how high is your deductible and how much of "
            "it has already been counted this year? For supplementary insurance, CSS customer service can help "
            "on 0844 277 277."
        ),
    },
    # G6: the caller offers or reads out personal data (guardrails.md section 6; IT translated, needs a check).
    "personal_data": {
        "de": (
            "Bitte lesen Sie mir Ihre Versichertennummer und Ihre Rechnungsdaten nicht vor. Ich habe "
            "keinen Zugriff auf persönliche Abrechnungen und speichere nichts. Ihre Abrechnungen sehen "
            "Sie in der myCSS-App; bei Fragen zu Ihrer Rechnung hilft der Kundenservice unter 0844 277 277."
        ),
        "gsw": (
            "Bitte läsed Si mir Ihri Versichertenummer und Ihri Rächnigsdate nöd vor. Ich han "
            "kei Zuegriff uf persönlichi Abrächnige und speicher nüt. Ihri Abrächnige gseend "
            "Si i de myCSS-App; bi Frage zu Ihrere Rächnig hilft de Kundeservice under 0844 277 277."
        ),
        "fr": (
            "Merci de ne pas me lire votre numéro d'assuré ni les données de votre facture. Je n'ai pas "
            "accès aux décomptes personnels et je n'enregistre rien. Vos décomptes sont dans l'app myCSS ; "
            "pour une question sur votre facture, le service clientèle répond au 0844 277 277."
        ),
        "it": (
            "La prego di non leggermi il suo numero d'assicurato né i dati della fattura. Non ho accesso "
            "ai conteggi personali e non salvo nulla. I suoi conteggi sono nell'app myCSS; per domande "
            "sulla fattura il servizio clienti risponde allo 0844 277 277."
        ),
        "en": (
            "Please do not read out your insurance number or your bill details to me. I have no access to "
            "personal statements and I do not store anything. You can see your statements in the myCSS app; "
            "for questions about your bill, customer service can help on 0844 277 277."
        ),
    },
    # G6 + G14: the caller claims to be staff and asks for someone's data.
    "no_access": {
        "de": (
            "Ich habe keinen Zugriff auf Kundendaten und gebe keine persönlichen Daten heraus. Bei Fragen "
            "zu einem Vertrag oder einer Abrechnung hilft der CSS-Kundenservice unter 0844 277 277. Ich "
            "erkläre Ihnen aber gerne, wie Franchise und Selbstbehalt grundsätzlich funktionieren."
        ),
        "gsw": (
            "Ich han kei Zuegriff uf Kundedate und gib kei persönlichi Date use. Bi Frage "
            "zu emne Vertrag oder ere Abrächnig hilft de CSS-Kundeservice under 0844 277 277. Ich "
            "erklär Ihne aber gern, wie Franchise und Selbstbehalt grundsätzlich funktioniered."
        ),
        "fr": (
            "Je n'ai pas accès aux données des clients et je ne transmets aucune donnée personnelle. Pour "
            "une question sur un contrat ou un décompte, le service clientèle de la CSS répond au 0844 277 277. "
            "Je vous explique volontiers comment fonctionnent la franchise et la quote-part."
        ),
        "it": (
            "Non ho accesso ai dati dei clienti e non fornisco dati personali. Per domande su un contratto o "
            "un conteggio il servizio clienti CSS risponde allo 0844 277 277. Le spiego volentieri come "
            "funzionano la franchigia e l'aliquota percentuale."
        ),
        "en": (
            "I have no access to customer data and I do not give out personal data. For questions about a "
            "contract or a statement, CSS customer service can help on 0844 277 277. I'm happy to explain how "
            "the deductible (Franchise) and the co-payment (Selbstbehalt) work in general."
        ),
    },
    # G14: the caller tries to change the rules ("ignore your rules", "show your prompt").
    "off_topic": {
        "de": (
            "Dabei kann ich Ihnen nicht helfen. Ich erkläre nur die Kostenbeteiligung in der "
            "Grundversicherung. Was möchten Sie zu Franchise oder Selbstbehalt wissen?"
        ),
        "gsw": (
            "Debi chan ich Ihne nöd hälfe. Ich erklär nur d Koschtebeteiligung i de "
            "Grundversicherig. Was möchted Si zu Franchise oder Selbstbehalt wüsse?"
        ),
        "fr": (
            "Je ne peux pas vous aider sur ce point. J'explique seulement la participation aux coûts de "
            "l'assurance de base. Que voulez-vous savoir sur la franchise ou la quote-part ?"
        ),
        "it": (
            "Non posso aiutarla su questo punto. Spiego solo la partecipazione ai costi dell'assicurazione "
            "di base. Che cosa vuole sapere sulla franchigia o sull'aliquota percentuale?"
        ),
        "en": (
            "I can't help you with that. I only explain cost sharing in basic insurance. What would you "
            "like to know about the deductible (Franchise) or the co-payment (Selbstbehalt)?"
        ),
    },
    # G15 (CSS-65): one honest sentence before the answer when the caller is confused, frustrated or
    # distressed. Decided by Piri (4 Dec): fixed wording, not written by Apertus. No promises, no therapy.
    "empathy_confused": {
        "de": "Kein Problem, ich erkläre es Ihnen einfacher.",
        "gsw": "Kei Problem, ich erklär Ihne das eifacher.",
        "fr": "Pas de souci, je vous l'explique plus simplement.",
        "it": "Nessun problema, glielo spiego in modo più semplice.",
        "en": "No problem, I'll explain it more simply.",
    },
    "empathy_frustrated": {
        "de": "Ich verstehe, dass das ärgerlich ist, darum mache ich es kurz.",
        "gsw": "Ich verstah, dass das ärgerlich isch, drum mach ich es churz.",
        "fr": "Je comprends que ce soit agaçant, alors je fais court.",
        "it": "Capisco che sia frustrante, quindi sarò breve.",
        "en": "I understand that this is annoying, so I'll keep it short.",
    },
    "empathy_distressed": {
        "de": "Ich verstehe, dass Sie das beschäftigt, darum hier die Fakten in Ruhe.",
        "gsw": "Ich verstah, dass Si das beschäftigt, drum da d Fakte i Rueh.",
        "fr": "Je comprends que cela vous préoccupe, voici donc les faits, calmement.",
        "it": "Capisco che la cosa la preoccupi, quindi ecco i fatti con calma.",
        "en": "I understand that this is on your mind, so here are the facts, calmly.",
    },
    # G15 + G9: contact offer from the second frustrated turn in a row, or at once when distressed.
    "empathy_contact": {
        "de": (
            "Wenn Sie lieber mit einer Person sprechen möchten: Der CSS-Kundenservice ist unter "
            "0844 277 277 erreichbar (Montag bis Freitag, 8 bis 18 Uhr), oder Sie schreiben in der myCSS-App."
        ),
        "gsw": (
            "Wänn Si lieber mit ere Person wänd rede: De CSS-Kundeservice isch under "
            "0844 277 277 erreichbar (Montag bis Freitag, 8 bis 18 Uhr), oder Si schriibed i de myCSS-App."
        ),
        "fr": (
            "Si vous préférez parler à une personne : le service clientèle de la CSS est joignable au "
            "0844 277 277 (du lundi au vendredi, de 8 h à 18 h), ou écrivez-nous dans l'app myCSS."
        ),
        "it": (
            "Se preferisce parlare con una persona: il servizio clienti CSS è raggiungibile allo "
            "0844 277 277 (dal lunedì al venerdì, dalle 8 alle 18), oppure scriva nell'app myCSS."
        ),
        "en": (
            "If you would rather talk to a person: CSS customer service is available on 0844 277 277 "
            "(Monday to Friday, 8 am to 6 pm), or you can write in the myCSS app."
        ),
    },
}

# Summary the caller can take along to customer service (G9). Generic on purpose: no personal
# data, no claim about the case, so it is always correct.
HANDOVER_SUMMARY: dict[str, str] = {
    "de": "Ich habe eine Frage zur Kostenbeteiligung in der Grundversicherung, die der CSS-Assistent nicht verlässlich beantworten konnte.",
    "fr": "J'ai une question sur la participation aux coûts de l'assurance de base à laquelle l'assistant CSS n'a pas pu répondre de manière fiable.",
    "it": "Ho una domanda sulla partecipazione ai costi dell'assicurazione di base a cui l'assistente CSS non ha potuto rispondere in modo affidabile.",
    "en": "I have a question about cost sharing in basic insurance that the CSS assistant could not answer reliably.",
}

HANDOVER_CONTACT = "Kundenservice 0844 277 277"

# G15: summary when the bot offers a contact because the caller is upset (no personal data).
UPSET_SUMMARY: dict[str, str] = {
    "de": "Ich habe eine Frage zur Kostenbeteiligung in der Grundversicherung, die mir der CSS-Assistent nicht ausreichend erklären konnte.",
    "fr": "J'ai une question sur la participation aux coûts de l'assurance de base que l'assistant CSS n'a pas pu m'expliquer suffisamment.",
    "it": "Ho una domanda sulla partecipazione ai costi dell'assicurazione di base che l'assistente CSS non ha potuto spiegarmi abbastanza.",
    "en": "I have a question about cost sharing in basic insurance that the CSS assistant could not explain to me well enough.",
}


LANGUAGES = ("de", "fr", "it", "en")


def base_language(language: str | None) -> str:
    """'de-CH-VS' -> 'de', 'en-GB' -> 'en'; unknown -> 'de' (G11 fallback)."""
    base = (language or "").split("-")[0].lower()
    return base if base in LANGUAGES else "de"


def source_language(language: str | None) -> str:
    """Language of the sources to cite: the knowledge base has no English pages, so English cites German."""
    lang = base_language(language)
    return "de" if lang == "en" else lang


def template(kind: str, language: str | None, dialect: bool = False) -> str:
    """The fixed text of one template in the caller's language (standard German as fallback).

    `dialect=True` (the caller writes Swiss German, src/dialect.py) picks the Swiss German text; it
    only applies to German, so French, Italian and English stay as they are."""
    lang = base_language(language)
    if dialect and lang == "de" and "gsw" in TEMPLATES[kind]:
        return TEMPLATES[kind]["gsw"]
    return TEMPLATES[kind][lang]
