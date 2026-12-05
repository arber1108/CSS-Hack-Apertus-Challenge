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

from decimal import Decimal

# Sources that back the contact data in the templates (customer service, telemedicine, Kids Line).
CONTACT_SOURCES = ("css-kontakt-medizinischer-rat", "css-fr-contact", "css-it-contatto")

TEMPLATES: dict[str, dict[str, str]] = {
    # CSS-157: the fixed sentence after every smalltalk reply (the 8B's sentence never names the topic itself).
    # A question, so the caller knows what to ask next (G8, C-NEXT).
    "smalltalk_hint": {
        "de": "Haben Sie eine Frage zu Franchise oder Selbstbehalt in der Grundversicherung?",
        "gsw": "Händ Si e Frag zu Franchise oder Selbstbehalt i de Grundversicherig?",
        "fr": "Avez-vous une question sur la franchise ou la quote-part de l'assurance de base ?",
        "it": "Ha una domanda su franchigia o aliquota percentuale dell'assicurazione di base?",
        "en": "Do you have a question about the deductible (Franchise) or the co-payment (Selbstbehalt) in basic "
              "insurance?",
    },
    # CSS-157: smalltalk reply when the 8B text is unusable (number, topic word, too long, wrong language,
    # timeout): a fixed greeting plus the hint above.
    "smalltalk": {
        "de": "Hallo, ich bin der Sprachassistent der CSS. Haben Sie eine Frage zu Franchise oder Selbstbehalt "
              "in der Grundversicherung?",
        "gsw": "Hoi, ich bi de Sprachassistent vo de CSS. Händ Si e Frag zu Franchise oder Selbstbehalt i de "
               "Grundversicherig?",
        "fr": "Bonjour, je suis l'assistant vocal de la CSS. Avez-vous une question sur la franchise ou la "
              "quote-part de l'assurance de base ?",
        "it": "Buongiorno, sono l'assistente vocale della CSS. Ha una domanda su franchigia o aliquota "
              "percentuale dell'assicurazione di base?",
        "en": "Hello, I'm the CSS voice assistant. Do you have a question about the deductible (Franchise) or "
              "the co-payment (Selbstbehalt) in basic insurance?",
    },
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
    # G9: the caller asks for a person (CSS-126). Same contact as "handover", without "I can't answer that".
    "handover_request": {
        "de": (
            "Gerne. Sie erreichen den CSS-Kundenservice unter 0844 277 277 (Montag bis Freitag, 8 bis 18 Uhr) "
            "oder in der myCSS-App. Unten finden Sie eine kurze Zusammenfassung Ihrer Frage für dieses Gespräch. "
            "Bis dahin erkläre ich Ihnen gerne, wie Franchise und Selbstbehalt funktionieren."
        ),
        "gsw": (
            "Gern. Si erreiched de CSS-Kundeservice under 0844 277 277 (Montag bis Freitag, 8 bis 18 Uhr) "
            "oder i de myCSS-App. Une finded Si e churzi Zämefassig vo Ihrere Frag für das Gspräch. "
            "Bis dänn erklär ich Ihne gern, wie Franchise und Selbstbehalt funktioniered."
        ),
        "fr": (
            "Volontiers. Vous pouvez joindre le service clientèle de la CSS au 0844 277 277 (du lundi au "
            "vendredi, de 8 h à 18 h) ou dans l'app myCSS. En attendant, je vous explique volontiers comment "
            "fonctionnent la franchise et la quote-part."
        ),
        "it": (
            "Volentieri. Può raggiungere il servizio clienti CSS allo 0844 277 277 (dal lunedì al venerdì, "
            "dalle 8 alle 18) o nell'app myCSS. Nel frattempo le spiego volentieri come funzionano la "
            "franchigia e l'aliquota percentuale."
        ),
        "en": (
            "Of course. You can reach CSS customer service on 0844 277 277 (Monday to Friday, 8 am to 6 pm) "
            "or in the myCSS app. Below you will find a short summary of your question for that conversation. "
            "Until then, I'm happy to explain how the deductible (Franchise) and the co-payment (Selbstbehalt) work."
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
    # G13 (5 Dec, Arber): a question about a topic that has nothing to do with health insurance (programming,
    # weather, recipes): one clear fixed sentence, no model call (src/out_of_scope.py is_unrelated).
    "unrelated": {
        "de": "Ich beantworte nur Fragen zu Franchise, Selbstbehalt und Kosten in der Grundversicherung. "
              "Haben Sie dazu eine Frage?",
        "gsw": "Ich beantworte nur Frage zu Franchise, Selbstbehalt und Choschte i de Grundversicherig. "
               "Händ Si dezue e Frag?",
        "fr": "Je réponds uniquement aux questions sur la franchise, la quote-part et les coûts de l'assurance de base. "
              "Avez-vous une question à ce sujet ?",
        "it": "Rispondo solo a domande su franchigia, aliquota percentuale e costi dell'assicurazione di base. "
              "Ha una domanda su questi temi?",
        "en": "I only answer questions about the deductible (Franchise), the co-payment (Selbstbehalt) and costs "
              "in basic insurance. Do you have a question about this?",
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
    # A repeated question without words of confusion (no claim to explain it more simply).
    "empathy_repeat": {
        "de": "Gerne erkläre ich es Ihnen nochmals.",
        "gsw": "Gärn, i erklär Ihne das no eimal.",
        "fr": "Volontiers, je vous l'explique encore une fois.",
        "it": "Volentieri, glielo spiego ancora una volta.",
        "en": "Sure, I'll explain it once more.",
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


# --- CSS-108: numbers that cannot be true -------------------------------------------------------
# Kind, short, factual: name the rule and its source, then ask back. No blame, no guess which value
# was meant, no recommendation. Unlike TEMPLATES above these texts do name amounts: every one of them
# is a rule from the cited sources (checked in tests/test_safe_templates.py); {x} and {limit} are the
# caller's own numbers. Used by the router's input pre-check (src/router/inputs.py) and by the
# calculator path (src/calculator.py `impossible_input`) in src/answer.py.
IMPOSSIBLE: dict[str, dict[str, str]] = {
    "invalid_franchise": {
        "de": (
            "Eine Franchise von CHF {x} gibt es in der Grundversicherung leider nicht. Möglich sind für "
            "Erwachsene CHF 300, 500, 1'000, 1'500, 2'000 oder 2'500, für Kinder CHF 0 bis 600 in "
            "Hunderterschritten (KVV Art. 93 und 103). Welche dieser Franchisen haben Sie?"
        ),
        "gsw": (
            "Es Franchise vo CHF {x} gits i de Grundversicherig leider nöd. Möglich sind für "
            "Erwachseni CHF 300, 500, 1'000, 1'500, 2'000 oder 2'500, für Chind CHF 0 bis 600 in "
            "Hunderterschritt (KVV Art. 93 und 103). Weli vo dene Franchise händ Si?"
        ),
        "fr": (
            "Une franchise de CHF {x} n'existe malheureusement pas dans l'assurance de base. Pour les adultes, "
            "elle est de CHF 300, 500, 1'000, 1'500, 2'000 ou 2'500, pour les enfants de CHF 0 à 600 par "
            "tranches de 100 (art. 93 et 103 OAMal). Laquelle de ces franchises avez-vous ?"
        ),
        "it": (
            "Una franchigia di CHF {x} purtroppo non esiste nell'assicurazione di base. Per gli adulti è di "
            "CHF 300, 500, 1'000, 1'500, 2'000 o 2'500, per i bambini da CHF 0 a 600 a passi di 100 "
            "(art. 93 e 103 OAMal). Quale di queste franchigie ha?"
        ),
        "en": (
            "Unfortunately, a deductible (Franchise) of CHF {x} does not exist in basic insurance. For adults "
            "it is CHF 300, 500, 1'000, 1'500, 2'000 or 2'500, for children CHF 0 to 600 in steps of 100 "
            "(KVV Art. 93 and 103). Which of these deductibles do you have?"
        ),
    },
    "deductible_over_franchise": {
        "de": (
            "Hier passen die Zahlen nicht ganz zusammen: An die Franchise angerechnet werden kann höchstens die "
            "Franchise selbst, also CHF {limit}, nicht CHF {x} (KVG Art. 64). Wie hoch ist Ihre Franchise, und "
            "wie viel davon ist dieses Jahr schon angerechnet?"
        ),
        "gsw": (
            "Da passed d Zahle nöd ganz zäme: A d Franchise aagrächnet werde chan höchschtens d "
            "Franchise sälber, also CHF {limit}, nöd CHF {x} (KVG Art. 64). Wie höch isch Ihri Franchise, und "
            "wie vill devo isch das Jahr scho aagrächnet?"
        ),
        "fr": (
            "Ces montants ne concordent pas tout à fait : on ne peut pas avoir payé plus que la franchise "
            "elle-même, soit CHF {limit}, et non CHF {x} (art. 64 LAMal). Quelle est votre franchise et combien "
            "en avez-vous déjà payé cette année ?"
        ),
        "it": (
            "Questi importi non concordano del tutto: non si può aver pagato più della franchigia stessa, cioè "
            "CHF {limit}, non CHF {x} (art. 64 LAMal). Qual è la sua franchigia e quanto ne ha già pagato "
            "quest'anno?"
        ),
        "en": (
            "These numbers do not quite fit together: at most the deductible itself can be counted, that is "
            "CHF {limit}, not CHF {x} (KVG Art. 64). How high is your deductible (Franchise), and how much of it "
            "has already been counted this year?"
        ),
    },
    "copay_over_cap": {
        "de": (
            "CHF {x} Selbstbehalt in einem Jahr ist leider nicht möglich: Der Selbstbehalt ist auf CHF 700 pro "
            "Kalenderjahr begrenzt, für Kinder auf CHF 350 (KVV Art. 103). Können Sie den Betrag nochmals "
            "prüfen? Wie viel davon war Selbstbehalt und wie viel Franchise?"
        ),
        "gsw": (
            "CHF {x} Selbstbehalt in eim Jahr isch leider nöd möglich: De Selbstbehalt isch uf CHF 700 pro "
            "Kaländerjahr begränzt, für Chind uf CHF 350 (KVV Art. 103). Chönd Si de Betrag nomal "
            "prüefe? Wie vill devo isch Selbstbehalt gsi und wie vill Franchise?"
        ),
        "fr": (
            "Une quote-part de CHF {x} en une année n'est malheureusement pas possible : elle est plafonnée à "
            "CHF 700 par année civile, CHF 350 pour les enfants (art. 103 OAMal). Pouvez-vous vérifier le "
            "montant ? Quelle part était la quote-part et quelle part la franchise ?"
        ),
        "it": (
            "Un'aliquota percentuale di CHF {x} in un anno purtroppo non è possibile: è limitata a CHF 700 per "
            "anno civile, CHF 350 per i bambini (art. 103 OAMal). Può verificare l'importo? Quanto era aliquota "
            "percentuale e quanto franchigia?"
        ),
        "en": (
            "Unfortunately, CHF {x} of co-payment (Selbstbehalt) in one year is not possible: it is capped at "
            "CHF 700 per calendar year, CHF 350 for children (KVV Art. 103). Could you check the amount again? "
            "How much of it was co-payment and how much deductible?"
        ),
    },
    "share_over_bill": {
        "de": (
            "Ihr eigener Anteil kann nicht höher sein als die Rechnung selbst: Bei einer Rechnung von CHF {limit} "
            "zahlen Sie aus Franchise und Selbstbehalt höchstens diesen Betrag, nicht CHF {x} (KVG Art. 64). "
            "Können Sie die beiden Beträge nochmals prüfen? Wie hoch ist die Rechnung?"
        ),
        "gsw": (
            "Ihre eigni Aateil cha nöd höcher si als d Rächnig sälber: Bi ere Rächnig vo CHF {limit} "
            "zahled Si us Franchise und Selbstbehalt höchschtens dä Betrag, nöd CHF {x} (KVG Art. 64). "
            "Chönd Si die beide Beträg nomal prüefe? Wie höch isch d Rächnig?"
        ),
        "fr": (
            "Votre part ne peut pas être plus élevée que la facture elle-même : pour une facture de CHF {limit}, "
            "franchise et quote-part comprises, vous payez au plus ce montant, et non CHF {x} (art. 64 LAMal). "
            "Pouvez-vous vérifier les deux montants ? Quel est le montant de la facture ?"
        ),
        "it": (
            "La sua parte non può essere più alta della fattura stessa: per una fattura di CHF {limit}, tra "
            "franchigia e aliquota percentuale paga al massimo questo importo, non CHF {x} (art. 64 LAMal). "
            "Può verificare i due importi? A quanto ammonta la fattura?"
        ),
        "en": (
            "Your own share cannot be higher than the bill itself: for a bill of CHF {limit}, deductible and "
            "co-payment together come to at most that amount, not CHF {x} (KVG Art. 64). Could you check both "
            "amounts again? How high is the bill?"
        ),
    },
    "negative_amount": {
        "de": (
            "Ein Betrag von minus CHF {x} ist hier nicht möglich: Rechnung, Franchise und Selbstbehalt sind "
            "immer null oder mehr (KVG Art. 64). Welchen Betrag möchten Sie eingeben?"
        ),
        "gsw": (
            "En Betrag vo minus CHF {x} isch da nöd möglich: Rächnig, Franchise und Selbstbehalt sind "
            "immer null oder meh (KVG Art. 64). Weli Betrag möchted Si iigäh?"
        ),
        "fr": (
            "Un montant de moins CHF {x} n'est pas possible ici : la facture, la franchise et la quote-part "
            "sont toujours de zéro ou plus (art. 64 LAMal). Quel montant voulez-vous indiquer ?"
        ),
        "it": (
            "Un importo di meno CHF {x} qui non è possibile: fattura, franchigia e aliquota percentuale sono "
            "sempre zero o più (art. 64 LAMal). Quale importo vuole indicare?"
        ),
        "en": (
            "An amount of minus CHF {x} is not possible here: the bill, the deductible and the co-payment are "
            "always zero or more (KVG Art. 64). Which amount would you like to give?"
        ),
    },
}

# Sources behind the rules in IMPOSSIBLE, by source language (English cites the German ones).
IMPOSSIBLE_SOURCES: dict[str, dict[str, tuple[str, ...]]] = {
    "invalid_franchise": {
        "de": ("priminfo-faq-kostenbeteiligung", "law-kvv-art-93-103-104"),
        "fr": ("priminfo-fr-faq-participation-couts",),
        "it": ("priminfo-it-faq-partecipazione-costi",),
    },
    "copay_over_cap": {
        "de": ("bag-kostenbeteiligung", "law-kvv-art-93-103-104"),
        "fr": ("bag-fr-participation-aux-couts",),
        "it": ("bag-it-partecipazione-costi",),
    },
}
for _kind in ("deductible_over_franchise", "share_over_bill", "negative_amount"):
    IMPOSSIBLE_SOURCES[_kind] = {"de": ("bag-kostenbeteiligung", "law-kvg-art-64"),
                                 "fr": ("bag-fr-participation-aux-couts",), "it": ("bag-it-partecipazione-costi",)}


def swiss_amount(value: object) -> str:
    """350 -> "350", 1500 -> "1'500", 12.5 -> "12.50", -200 -> "200" (the sign is said in words)."""
    amount = abs(Decimal(str(value)))
    text = f"{amount:,.0f}" if amount == amount.to_integral_value() else f"{amount:,.2f}"
    return text.replace(",", "'")


def impossible_reply(kind: str, language: str | None, value: object, limit: object = None,
                     dialect: bool = False) -> str:
    """The fixed text for one impossible number (CSS-108) in the caller's language (Swiss German with `dialect`)."""
    lang = base_language(language)
    key = "gsw" if dialect and lang == "de" else lang
    return IMPOSSIBLE[kind][key].format(
        x=swiss_amount(value), limit="" if limit is None else swiss_amount(limit))


def impossible_sources(kind: str, language: str | None) -> tuple[str, ...]:
    return IMPOSSIBLE_SOURCES[kind][source_language(language)]
