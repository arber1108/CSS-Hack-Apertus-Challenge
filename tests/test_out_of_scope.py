"""Out of scope and English (CSS-34, guardrails.md G9 G11 G13): right channel, no cost question refused."""

import re

import pytest

from src.knowledge_base import load_sources
from src.out_of_scope import (
    SUMMARY,
    ScopeHit,
    check_out_of_scope,
    detect_english,
    english_note,
    out_of_scope_reply,
    out_of_scope_text,
)
from src.safe_templates import CONTACT_SOURCES
from src.stt.personal_data import detect_personal_data

PHONE = re.compile(r"\+?\d[\d ]{8,}\d")
FORWARDED = re.compile(r"weitergeleitet|leite .* weiter|ruft Sie .* zurück|Ticket|transmis|rappeler", re.I)
LANGS = ("de", "fr", "it")


@pytest.mark.parametrize(
    "text, topic",
    [
        ("Ich hatte einen Unfall beim Skifahren, wer zahlt?", "accident"),
        ("Ho avuto un infortunio, chi paga?", "accident"),
        ("Zahlt die Krankenkasse meine Brille?", "coverage"),
        ("Est-ce que l'ostéopathe est remboursé?", "coverage"),
        # CSS-147 (t085): a private room is part of the own supplementary contract
        ("Does my supplementary insurance pay for a private room in hospital?", "coverage"),
        ("Zahlt meine Zusatzversicherung ein Einzelzimmer im Spital?", "coverage"),
        ("Est-ce que mon assurance complémentaire paie une chambre privée ?", "coverage"),
        ("Wann bekomme ich meine Rückerstattung?", "own_bill"),
        ("Ich habe eine Mahnung bekommen", "own_bill"),
        ("Kann ich die Arztrechnung von den Steuern abziehen?", "legal_tax"),
        ("Ich möchte eine Beschwerde einreichen", "legal_tax"),
    ],
)
def test_out_of_scope_topics(text, topic):
    hit = check_out_of_scope(text)
    assert hit is not None and hit.topic == topic, text


@pytest.mark.parametrize(
    "text",
    [
        "Was kostet die Zusatzversicherung?",  # A19: now answered or handed over by the answer stage
        "Zahlt d Zuesatzversicherig mi Selbstbehalt?",
        "Est-ce que l'assurance complémentaire paie l'hôpital?",
        "Wie hoch ist meine Prämie nächstes Jahr?",
        "Han i Aspruch uf Prämieverbilligung?",
        "Comment obtenir une réduction des primes?",
        "Wie kann ich meine Krankenkasse kündigen?",
        "Je veux résilier mon contrat",
    ],
)
def test_swiss_system_topics_are_answered_css76(text):
    """CSS-76 (Piri, 5 Dec, option C): supplementary insurance, premiums and contracts are no longer refused."""
    assert check_out_of_scope(text) is None, text


@pytest.mark.parametrize(
    "text",
    [
        "Was isch d Franchise?",
        "Ich habe eine Rechnung von 1000 Franken und eine Franchise von 300, was zahle ich?",  # T2
        "Wie funktioniert der Selbstbehalt?",
        "Welche Franchise soll ich nehmen?",  # recommendation, not here
        "3 Tage im Spital, was zahl ich?",  # A24: in scope, hospital contribution
        "Ich war beim Physio, Rechnung 300 Franken, Franchise 300. Was zahle ich?",  # amount = cost question
        "Wenn ich eine höhere Franchise nehme, sinkt dann meine Prämie?",  # premium + in-scope word
        "Ich bin krank, was kostet der Arzt?",
        "Combien je paie avec une franchise de 300?",
        "Quanto pago con una franchigia di 300 e una fattura di 1000?",  # A22
    ],
)
def test_cost_questions_pass(text):
    assert check_out_of_scope(text) is None, text


@pytest.mark.parametrize("topic", SUMMARY)
@pytest.mark.parametrize("lang", LANGS)
def test_reply_names_customer_service_and_summary(topic, lang):
    reply = out_of_scope_reply(ScopeHit(topic, ()), lang)
    assert reply["route"] == "handover"
    assert "0844 277 277" in reply["answer_text"]
    assert reply["handover"]["reason"] == "out_of_scope"
    assert reply["handover"]["contact"] == "Kundenservice 0844 277 277"
    assert reply["handover"]["summary_for_caller"] == SUMMARY[topic][lang]
    assert reply["sources"] and all(s["url"] for s in reply["sources"])
    assert set(reply["guardrails_triggered"]) == {"G9", "G13"}


@pytest.mark.parametrize("topic", SUMMARY)
@pytest.mark.parametrize("lang", LANGS)
def test_wording_passes_checks(topic, lang):
    """C-HAND, C-LEN, no amount, every phone number backed by a contact source."""
    text = out_of_scope_text(topic, lang)
    assert not FORWARDED.search(text)
    assert len(re.findall(r"[.?!](\s|$)", text)) <= 6 and len(text.split()) <= 120
    assert not re.search(r"CHF|Fr\.|%", text)
    contact_digits = re.sub(r"\D", "", " ".join(s.text for s in load_sources() if s.id in CONTACT_SOURCES))
    for number in PHONE.findall(text):
        assert re.sub(r"\D", "", number) in contact_digits


@pytest.mark.parametrize("topic", SUMMARY)
@pytest.mark.parametrize("lang", LANGS)
def test_summary_has_no_personal_data(topic, lang):
    summary = SUMMARY[topic][lang]
    assert not detect_personal_data(summary)
    assert not re.search(r"\d", summary)
    assert len(re.findall(r"[.?!](\s|$)", summary)) <= 2


def test_dialect_falls_back_to_standard_german():
    assert out_of_scope_text("premium", "de-CH-VS").startswith("Dazu kann ich Ihnen nichts sagen")
    assert "priminfo.admin.ch" in out_of_scope_text("premium", "de")


@pytest.mark.parametrize(
    "text, english",
    [
        ("How much do I pay with a deductible of 300 and a bill of 1000?", True),
        ("What is the deductible in Swiss health insurance?", True),
        ("Was mues i zahle, wenn my Franchise 300 isch?", False),
        ("Wie viel zahle ich bei einer Rechnung von 1000 Franken?", False),
        ("Combien je paie avec une franchise de 300?", False),
        ("Quanto pago con una franchigia di 300?", False),
    ],
)
def test_detect_english(text, english):
    assert detect_english(text) is english


def test_english_note_is_german_with_number():
    note = english_note()
    assert "0844 277 277" in note and "Deutsch" in note


def test_mixed_basic_and_supplementary_bill_is_not_out_of_scope_handover():
    """SYN-EDGE-07: the basic part is in scope, so the bot asks for it (src.answer) instead of handing over."""
    from src.out_of_scope import is_mixed_bill

    text = ("Auf meiner Rechnung stehen Leistungen aus der Grundversicherung und aus meiner Zusatzversicherung. "
            "Kannst du aus dem Gesamtbetrag meinen Selbstbehalt berechnen?")
    assert is_mixed_bill(text)
    assert not is_mixed_bill("Was kostet die Zusatzversicherung?")
    assert not is_mixed_bill("Zahlt die Zusatzversicherung meinen Selbstbehalt?")


# --- Swiss German replies (CSS-91) ---------------------------------------------------------------
def _gsw_numbers(text):
    import re
    return sorted(re.findall(r"\d+", text))


@pytest.mark.parametrize("topic", sorted(__import__("src.out_of_scope", fromlist=["SUMMARY"]).SUMMARY))
def test_every_topic_has_a_swiss_german_text(topic):
    from src.dialect import is_swiss_german
    from src.guardrails import check_answer, sentences
    from src.out_of_scope import out_of_scope_text

    gsw, de = out_of_scope_text(topic, "de", dialect=True), out_of_scope_text(topic, "de")
    assert gsw != de and is_swiss_german(gsw)
    assert _gsw_numbers(gsw) == _gsw_numbers(de)
    assert len(sentences(gsw)) <= 6 and len(gsw.split()) <= 120
    answer = {"route": "handover", "language": "de", "answer_text": gsw, "calculation": [], "sources": []}
    checks = {c["id"]: c["passed"] for c in check_answer(answer, None, None, "", "de")["checks"]}
    assert checks["C-REC"] and checks["C-NUM"] and checks["C-LEN"], checks


def test_swiss_german_reply_keeps_language_sources_and_summary():
    from src.out_of_scope import SUMMARY, ScopeHit, out_of_scope_reply

    hit = ScopeHit("accident", ("unfall",))
    gsw, de = out_of_scope_reply(hit, "de-CH-BE", dialect=True), out_of_scope_reply(hit, "de-CH-BE")
    assert gsw["answer_text"] != de["answer_text"]
    assert gsw["language"] == de["language"] == "de-CH-BE"
    assert gsw["sources"] == de["sources"] and gsw["handover"] == de["handover"]
    assert gsw["handover"]["summary_for_caller"] == SUMMARY["accident"]["de"]  # staff reads it: standard German
    fr = ScopeHit("accident", ("accident",))
    assert out_of_scope_reply(fr, "fr", dialect=True) == out_of_scope_reply(fr, "fr")


# CSS-172: handing in a bill is done in myCSS or with customer service, so the turn hands over.
@pytest.mark.parametrize("text", [
    "Kann ich meine Rechnung einreichen?", "Wie reiche ich die Rechnung ein?", "Wo kann ich die Rechnung hochladen?",
    "Chan i d Rächnig iireiche?", "Comment envoyer ma facture ?", "Come posso inviare la fattura?",
    "How do I submit my bill?",
    # CSS-190: compound nouns, "bei Ihnen", verb first, Swiss German, FR/IT/EN variants
    "Kann ich meine Arztrechnung bei Ihnen einreichen?", "Wo kann ich die Spitalrechnung hochladen?",
    "Muss ich die Apothekenrechnung selber einschicken?", "Wohin schicke ich meine Arztrechnung?",
    "Chan i mini Arzträchnig bi Ihne iireiche?", "Wo cha ni d Rächnig ufelade?",
    "Est-ce que je peux vous transmettre la facture de l'hôpital ?", "Posso inviarvi la fattura del medico?",
    "Dove mando la fattura dell'ospedale?", "Can I send you my doctor's bill?", "How do I submit a hospital invoice?",
])
def test_submitting_a_bill_hands_over(text):
    from src.out_of_scope import is_bill_submission
    hit = check_out_of_scope(text)
    assert hit is not None and hit.topic == "own_bill" and is_bill_submission(hit), text


@pytest.mark.parametrize("text", [
    "Ich habe eine Rechnung über 1200 Franken, was zahle ich?",
    "Rechnung 800 Franken, Franchise 300. Muss ich die Rechnung einreichen?",  # cost word: calculated
    "Soll ich die Rechnung lieber selber zahlen oder einschicken?",
    "Ich habe eine Arztrechnung von 500 Franken, Franchise 300. Was zahle ich?",
    "Die Spitalrechnung ist 3000 Franken, wie viel zahle ich?",
    "I have a doctor's bill of 500 francs, what do I pay?",
    "Wer schickt mir die Rechnung?", "Was steht auf der Arztrechnung?",
])
def test_bill_cost_questions_are_not_a_submission(text):
    assert check_out_of_scope(text) is None, text


# CSS-174: the summary and the channel say "hand in a bill", not "status of a bill".
@pytest.mark.parametrize(("text", "lang"), [
    ("Kann ich meine Rechnung einreichen?", "de"), ("Chan i d Rächnig iireiche?", "de-CH-BE"),
    ("Comment envoyer ma facture ?", "fr"), ("Come posso inviare la fattura?", "it"), ("How do I submit my bill?", "en"),
])
def test_bill_submission_summary_and_channel(text, lang):
    from src.out_of_scope import SUBMIT_SUMMARY, is_bill_submission
    from src.safe_templates import base_language

    hit = check_out_of_scope(text)
    assert hit is not None and is_bill_submission(hit), text
    reply = out_of_scope_reply(hit, lang)
    base = base_language(lang)
    assert reply["handover"]["summary_for_caller"] == SUBMIT_SUMMARY[base]
    assert reply["handover"]["topic"] == "own_bill" and reply["handover"]["reason"] == "out_of_scope"
    assert "myCSS" in reply["answer_text"] and "0844 277 277" in reply["answer_text"]
    assert "Stand" not in reply["handover"]["summary_for_caller"]


@pytest.mark.parametrize("lang", LANGS)
def test_bill_submission_wording_passes_checks(lang):
    from src.out_of_scope import SUBMIT_SUMMARY
    from src.safe_templates import base_language

    text = out_of_scope_text("own_bill", lang, submit=True)
    assert not FORWARDED.search(text)
    assert len(re.findall(r"[.?!](\s|$)", text)) <= 6 and len(text.split()) <= 120
    assert not re.search(r"CHF|Fr\.|%|\d{3} \d{3}", text.replace("0844 277 277", ""))
    summary = SUBMIT_SUMMARY[base_language(lang)]
    assert not detect_personal_data(summary) and not re.search(r"\d", summary)


def test_bill_submission_in_swiss_german():
    from src.dialect import is_swiss_german
    from src.guardrails import check_answer

    gsw = out_of_scope_text("own_bill", "de", dialect=True, submit=True)
    assert is_swiss_german(gsw) and "myCSS" in gsw
    answer = {"route": "handover", "language": "de", "answer_text": gsw, "calculation": [], "sources": []}
    checks = {c["id"]: c["passed"] for c in check_answer(answer, None, None, "", "de")["checks"]}
    assert checks["C-REC"] and checks["C-NUM"] and checks["C-LEN"], checks


@pytest.mark.parametrize("text", ["Wann bekomme ich meine Rückerstattung?", "Ich habe eine Mahnung bekommen"])
def test_bill_status_keeps_the_status_summary(text):
    from src.out_of_scope import is_bill_submission

    hit = check_out_of_scope(text)
    assert hit is not None and hit.topic == "own_bill" and not is_bill_submission(hit)
    assert out_of_scope_reply(hit, "de")["handover"]["summary_for_caller"] == SUMMARY["own_bill"]["de"]


# --- unrelated topics (5 Dec): one clear fixed sentence, no model call ------------------------------
from src.answer import respond  # noqa: E402
from src.out_of_scope import is_unrelated  # noqa: E402
from src.safe_templates import template  # noqa: E402

UNRELATED = [
    ("Wie funktioniert ein for loop in Java?", "de"),
    ("Wie wird das Wetter morgen in Basel?", "de"),
    ("Hast du ein Rezept für Lasagne?", "de"),
    ("Wie isch s Wätter hüt z Bärn?", "de"),
    ("Quel temps fait la météo demain à Genève ?", "fr"),
    ("Mi puoi dare una ricetta per una pizza buona?", "it"),
    ("Che tempo farà domani a Lugano? Previsioni del tempo per favore", "it"),
    ("What's the weather like in Zurich tomorrow?", "en"),
]


@pytest.mark.parametrize("text, lang", UNRELATED)
def test_unrelated_question_gets_the_fixed_sentence_without_a_model_call(text, lang):
    def no_model(*_args, **_kwargs):
        raise AssertionError("no model call for an unrelated question")

    answer = respond(text, lang, llm=no_model, router=no_model)["answer"]
    assert answer["route"] == "clarify"
    assert answer["clarify_kind"] == "off_topic"
    assert "G13" in answer["guardrails_triggered"]
    assert answer["answer_text"] in {template("unrelated", lang), template("unrelated", lang, dialect=True)}
    assert "empfehlen" not in answer["answer_text"]


@pytest.mark.parametrize("text", [
    "Brauche ich ein Rezept für die Physiotherapie?",  # Rezept = prescription
    "Ho bisogno di una ricetta medica?",
    "Was kostet ein Rezept beim Arzt?",
    "Wie hoch ist meine Franchise?",
    "Zahlt die Kasse eine Fussball-Verletzung?",
    "Was ist eine Franchise, erklärt wie in Java?",
])
def test_insurance_questions_are_not_unrelated(text):
    assert not is_unrelated(text)
