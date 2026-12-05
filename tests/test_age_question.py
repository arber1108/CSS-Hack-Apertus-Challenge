"""Age questions ("Ab welchem Alter kann ich die Versicherung meiner Eltern übernehmen?") are answered with sources.

Alperen's widget test, 5 Dec: the same question three ways got a "no source" handover, the "nicht sicher
verstanden" fallback and the amounts question ("Wie hoch ist Ihre Franchise ...") with the amounts chips.
"""

from types import SimpleNamespace

import pytest

from src.age_question import is_age_question
from src.answer import age_pages, asks_own_cost, is_open_question, respond, select_sources
from src.router import route
from src.safe_templates import template
from tests.test_router import CONFIG, transport_for

# The three voice turns of the widget test (STT output, 5 Dec), then the other languages.
WIDGET_TURNS = [
    "Wie alt muss ich sein, um meine Versicherung von meinen Eltern auf mich übernehmen zu können?",
    "Wie alt muss ich sein, um die Versicherungen meiner Eltern auf mich übernehmen zu können?",
    "Ab welchem Alter kann ich die Versicherung meiner Eltern übernehmen?",
]
PHRASINGS = {
    "de": [*WIDGET_TURNS,
           "Ab wann bin ich volljährig und kann meine Krankenkasse selber machen?",
           "Ab welchem Alter muss mein Kind die normale Franchise für Erwachsene zahlen?",
           "Wann kann ich die Krankenkasse meiner Eltern übernehmen?",
           "Bis wann bin ich bei meinen Eltern versichert?",
           "Wenn ich 18 werde, muss ich dann eine eigene Versicherung haben?",
           # Mac re-test of PR 364: no age word, but the same question and the same rules.
           "Kann ich die Police meiner Eltern auf meinen Namen umschreiben lassen?"],
    "gsw": ["Ab wellem Alter chan ich d Versicherig vo mine Eltere übernäh?",
            "Wie alt muess i si, dass i mini Krankekasse sälber cha übernäh?",
            "Ab wenn chan ich d Versicherig vo mine Eltere übernäh?"],
    "fr": ["À partir de quel âge puis-je reprendre l'assurance de mes parents ?",
           "Quel âge faut-il avoir pour avoir sa propre assurance maladie sans ses parents ?"],
    "it": ["A che età posso prendere in carico l'assicurazione dei miei genitori?",
           "Quanti anni devo avere per avere la mia cassa malati senza i miei genitori?"],
    "en": ["At what age can I take over my parents' health insurance?",
           "When can I take over my parents' insurance?",
           "How old do I have to be to take over my insurance from my parents?"],
}
ALL = [(lang, text) for lang, texts in PHRASINGS.items() for text in texts]

NOT_AGE = [
    "Ab wann gilt der Selbstbehalt?",  # CSS case 3
    "Ab wann zahle ich Selbstbehalt?",
    "Ab wann im Jahr gilt die Franchise wieder?",
    "Ich bin 18 und habe eine Rechnung von 800 Franken, Franchise 300. Was zahle ich?",  # amounts: a cost question
    "Was ist der Unterschied zwischen Franchise und Selbstbehalt?",
    "I han e Rächnig übercho. Wie viel muess ich zahle?",  # CSS case 8
    "Wie alt ist der Arzt?",
    # Review of PR 364: an age next to a bill or "how much" is a cost question.
    "Ich bin 19 Jahre alt und habe eine Arztrechnung bekommen. Wie viel Franchise muss ich davon zahlen?",
    "J'ai 18 ans et une facture, combien je paie ?",
    "I am 18 and got a bill, how much do I pay?",
    "Ich bin 18 und habe achthundert Franken Rechnung, was zahle ich?",
    "Ab wann übernimmt die Krankenkasse die Kosten für meine Eltern?",  # costs for the parents, not an age
]

ANSWERS = {
    "de": ("Mit 18 Jahren sind Sie volljährig und können selbst entscheiden. Kinder bis 18 Jahre "
           "zahlen keine ordentliche Franchise und höchstens CHF 350 Selbstbehalt pro Jahr. Danach gelten "
           "die Regeln für Erwachsene: Franchise ab CHF 300 und höchstens CHF 700 Selbstbehalt pro Jahr. Den Vertrag "
           "auf Ihren Namen übertragen Sie mit dem CSS-Kundenservice."),
    "fr": ("À 18 ans, vous êtes majeur et pouvez décider vous-même. Les enfants et les adolescents jusqu'à 18 ans ne "
           "paient pas de franchise ordinaire et au plus 350 francs de quote-part par an. Ensuite, les règles pour "
           "adultes s'appliquent : franchise dès 300 francs et quote-part de 700 francs au plus par an. Pour transférer "
           "le contrat à votre nom, adressez-vous au service clientèle de la CSS."),
    "it": ("A 18 anni è maggiorenne e può decidere da sé. I bambini e gli adolescenti fino a 18 anni compiuti non "
           "pagano la franchigia ordinaria e al massimo 350 franchi di aliquota all'anno. Dopo valgono le regole per "
           "gli adulti: franchigia da 300 franchi e al massimo 700 franchi di aliquota all'anno. Per trasferire il "
           "contratto a suo nome si rivolga al servizio clienti della CSS."),
    "en": ("At 18 you are of age and can decide for yourself. Children up to 18 pay no ordinary "
           "deductible (Franchise) and at most CHF 350 co-payment (Selbstbehalt) per year. After that the adult rules "
           "apply: a deductible from CHF 300 and at most CHF 700 co-payment per year. To move the contract to your "
           "own name, contact the CSS customer service."),
}
CITED = {"de": ["law-zgb-art-12-14", "bag-kostenbeteiligung"], "fr": ["law-zgb-art-12-14", "bag-fr-participation-aux-couts"],
         "it": ["law-zgb-art-12-14", "bag-it-partecipazione-costi"], "en": ["law-zgb-art-12-14", "bag-kostenbeteiligung"]}


@pytest.mark.parametrize("lang,text", ALL)
def test_age_questions_are_recognised(lang, text):
    assert is_age_question(text)


@pytest.mark.parametrize("text", NOT_AGE)
def test_cost_questions_are_not_age_questions(text):
    assert not is_age_question(text)


def fake_llm(lang, prompts):
    def llm(messages, schema, fast):
        if fast and "question" in schema.get("properties", {}):
            return {"question": messages[-1]["content"]}  # unchanged rewrite: dropped
        if fast:
            return {"needs_calculation": False, "bill": None, "deductible": None}
        prompts.append(messages)
        return {"answer_text": ANSWERS[lang], "sources": CITED[lang], "assumptions": [], "not_covered": False}

    return llm


@pytest.mark.parametrize("router_result", [
    SimpleNamespace(label="clarify", abstain=False, confidence=0.91, rule=None),  # turn 3: clarify 91 %
    SimpleNamespace(label="clarify", abstain=True, confidence=0.4, rule=None),  # turn 2: abstain
], ids=["clarify", "abstain"])
@pytest.mark.parametrize("lang,text", ALL)
def test_router_clarify_on_an_age_question_is_answered_with_sources(monkeypatch, lang, text, router_result):
    monkeypatch.setenv("RETRIEVAL", "off")
    prompts = []
    answer_lang = "de" if lang == "gsw" else lang
    # The widget sends its language (DE/FR/IT/EN switch) with every turn.
    record = respond(text, answer_lang, [], llm=fake_llm(answer_lang, prompts), router=lambda t, h=None: router_result)
    answer = record["answer"]
    assert answer["route"] == "explain", answer
    assert record["router"]["overridden"] == "age_question"
    assert "law-zgb-art-12-14" in record["retrieved_sources"] and "law-kvg-art-64" in record["retrieved_sources"]
    assert {s["id"] for s in answer["sources"]} >= {"law-zgb-art-12-14"}
    assert "18" in answer["answer_text"]
    system = prompts[0][0]["content"]
    assert "Volljährig ist, wer das 18. Lebensjahr vollendet hat." in system  # ZGB Art. 14, in every language
    assert "from what age they can take over" in prompts[0][-1]["content"]  # the age brief


def test_the_widget_conversation_never_asks_for_amounts(monkeypatch):
    """The three turns of the widget test in a row, with the router replies of that test."""
    monkeypatch.setenv("RETRIEVAL", "off")
    replies = iter([SimpleNamespace(label="answer", abstain=False, confidence=0.9, rule=None),
                    SimpleNamespace(label="clarify", abstain=True, confidence=0.4, rule=None),
                    SimpleNamespace(label="clarify", abstain=False, confidence=0.91, rule=None)])
    history = []
    for text in WIDGET_TURNS:
        record = respond(text, "de", history, llm=fake_llm("de", []), router=lambda t, h=None: next(replies))
        answer = record["answer"]
        assert answer["route"] == "explain" and not answer.get("handover"), answer
        assert answer.get("clarify_kind") is None
        assert template("clarify_amounts", "de") not in answer["answer_text"]
        history += [{"role": "user", "content": text}, {"role": "assistant", "content": answer["answer_text"]}]


@pytest.mark.parametrize("lang", ["de", "fr", "it", "en"])
def test_the_age_pages_are_in_the_full_context(lang):
    text = dict(ALL)[lang] if lang != "de" else WIDGET_TURNS[2]
    chosen = set(select_sources(text, lang))
    assert set(age_pages(text, lang)) <= chosen
    assert {"law-zgb-art-12-14", "law-kvg-art-64", "bag-faq-praemien-kosten"} <= chosen
    assert age_pages("Was ist eine Franchise?", lang) == []


@pytest.mark.parametrize("probs", [
    {"answer": 0.06, "clarify": 0.91, "decline": 0.02, "emergency": 0.01},  # clarify, sure
    {"answer": 0.45, "clarify": 0.35, "decline": 0.1, "emergency": 0.1},  # abstain
])
@pytest.mark.parametrize("text", WIDGET_TURNS + [t for _, t in ALL if t not in WIDGET_TURNS])
def test_the_router_answers_age_questions(text, probs):
    chosen = max(probs, key=probs.get)
    result = route(text, config=CONFIG, transport=transport_for(chosen, probs))
    assert result.label == "answer" and not result.abstain and result.reason == "age_question_not_clarify"


def test_the_router_still_asks_back_on_cost_questions():
    probs = {"answer": 0.06, "clarify": 0.91, "decline": 0.02, "emergency": 0.01}
    result = route("I han e Rächnig übercho. Wie viel muess ich zahle?", config=CONFIG,
                   transport=transport_for("clarify", probs))
    assert result.label == "clarify"


# --- which clarifying question --------------------------------------------------------------------------------------

def test_the_amounts_question_needs_a_cost_question():
    assert asks_own_cost("Ich habe gerade eine Rechnung bekommen und möchte wissen, wie viel ich davon selber zahlen muss.")
    assert asks_own_cost("J'ai une facture de 300 francs. Qu'est-ce que je dois payer ?")
    assert asks_own_cost("Und jetzt?", [{"role": "user", "content": "Rechnung 800, was zahle ich?"},
                                        {"role": "assistant", "content": "Wie hoch ist Ihre Franchise?"}])
    for text in ("Wivill choschtet mich das jetz, wenn ich zum Dokter gaa?", "Alors, c'est combien ?", "E quindi quanto?",
                 "Wie viel Franchise han ich no offe?", "Äh ja also d Franchise... zwöi... wie vill isch das jetz?"):
        assert asks_own_cost(text), text
    assert not asks_own_cost("Wie funktioniert das mit dem Vertrag eigentlich genau bei euch?")
    assert not asks_own_cost("Ab welchem Alter kann ich die Versicherung meiner Eltern übernehmen?")
    assert is_open_question("Ab welchem Alter kann ich die Versicherung meiner Eltern übernehmen?")
    assert not is_open_question("Und jetz?") and not is_open_question("Franchise.")


@pytest.mark.parametrize("text,kind,key", [
    ("ja hallo also wegen dem Ding da, Sie wissen schon", "unclear", "clarify_unclear"),  # e062
    ("I han e Rächnig übercho. Wie viel muess ich zahle?", "amounts", "clarify_amounts"),  # CSS case 8
    ("Ich habe eine Rechnung erhalten und will wissen, wie viel ich selbst bezahlen muss.", "amounts", "clarify_amounts"),
])
def test_a_router_clarify_asks_for_amounts_only_on_a_cost_question(text, kind, key):
    def llm(messages, schema, fast):  # pragma: no cover - a clarifying question calls no model
        raise AssertionError("no model call expected")

    router = lambda t, h=None: SimpleNamespace(label="clarify", abstain=False, confidence=0.9, rule=None)  # noqa: E731
    answer = respond(text, "de", [], llm=llm, router=router)["answer"]
    assert answer["route"] == "clarify" and answer["clarify_kind"] == kind
    dialect = "Rächnig" in text
    assert answer["answer_text"] == template(key, "de", dialect)


# --- the general rule: a real question without amounts is never asked back --------------------------------------

@pytest.mark.parametrize("abstain", [False, True])
@pytest.mark.parametrize("text,lang", [
    ("Wie funktioniert das mit dem Vertrag eigentlich genau bei euch?", "de"),
    ("Kann ich bei der CSS meine Adresse selber im Vertrag ändern?", "de"),
    ("Est-ce que je peux changer mon adresse moi-même dans mon contrat ?", "fr"),
    ("Can I get my insurance documents sent by email instead?", "en"),
])
def test_a_real_question_without_amounts_goes_to_the_answer_step(monkeypatch, text, lang, abstain):
    monkeypatch.setenv("RETRIEVAL", "off")
    called = []

    def llm(messages, schema, fast):
        if fast and "question" in schema.get("properties", {}):
            return {"question": text}
        if fast:
            return {"needs_calculation": False, "bill": None, "deductible": None}
        called.append(messages)
        return {"answer_text": "", "sources": [], "assumptions": [], "not_covered": True}  # no source: hand over

    router = lambda t, h=None: SimpleNamespace(label="clarify", abstain=abstain, confidence=0.9, rule=None)  # noqa: E731
    record = respond(text, lang, [], llm=llm, router=router)
    assert called, "the answer step must decide with the sources"
    assert record["router"]["overridden"] == "question_without_amounts"
    assert record["answer"]["route"] == "handover"  # honest: no source, the customer service takes over
    assert template("clarify_amounts", lang) not in record["answer"]["answer_text"]


@pytest.mark.parametrize("text", ["Und jetz?", "Franchise.", "ja hallo also wegen dem Ding da, Sie wissen schon",
                                  "Äh ja also d Franchise... zwöi... und denn het dä gseit... wie vill isch das jetz?"])
def test_fragments_and_cost_questions_are_still_asked_back(text):
    def llm(messages, schema, fast):  # pragma: no cover - a clarifying question calls no 70B
        if fast:
            return {"question": text} if "question" in schema.get("properties", {}) else {"needs_calculation": False}
        raise AssertionError("no answer call expected")

    router = lambda t, h=None: SimpleNamespace(label="clarify", abstain=False, confidence=0.9, rule=None)  # noqa: E731
    assert respond(text, "de", [], llm=llm, router=router)["answer"]["route"] == "clarify"


def test_an_unsure_router_that_leaned_to_decline_keeps_its_fallback():
    """"Ab welchem Alter lohnt sich eine hohe Franchise?" must never lose the no-recommendation path (rule 2)."""
    text = "Ab welchem Alter kann ich bei der Versicherung meiner Eltern die Franchise ändern?"
    probs = {"answer": 0.40, "clarify": 0.05, "decline": 0.45, "emergency": 0.10}
    result = route(text, config=CONFIG, transport=transport_for("decline", probs))
    assert result.label == "clarify" and result.abstain  # the usual fallback, not `answer`

    def llm(messages, schema, fast):  # pragma: no cover - the fallback calls no 70B
        if fast:
            return {"question": text} if "question" in schema.get("properties", {}) else {"needs_calculation": False}
        raise AssertionError("no answer call expected")

    router = lambda t, h=None: SimpleNamespace(label="clarify", raw_label="decline", abstain=True,  # noqa: E731
                                               confidence=0.45, rule=None)
    assert respond(text, "de", [], llm=llm, router=router)["answer"]["route"] == "clarify"


def test_the_brief_keeps_to_the_wording_the_checks_accept():
    from src.answer import _AGE_BRIEF, _topic_briefs
    assert "Geburtstag" in _AGE_BRIEF and "no 'Geburtstag'" in _AGE_BRIEF
    assert "usually the parents" not in _AGE_BRIEF
    assert "already insured" in _AGE_BRIEF and "Never write that the insurance or the policy" in _AGE_BRIEF
    assert "never point to another insurer" in _AGE_BRIEF
    for text in ("Est-ce que je peux mettre le contrat de mes parents à mon nom ?", "Can I move my parents' policy to my own name?"):
        assert is_age_question(text), text
    assert any("from what age they can take over" in b for b in _topic_briefs(WIDGET_TURNS[2], "de"))
    # Premium reductions have their own brief and pages.
    ipv = "Bis zu welchem Alter bekomme ich in Ausbildung Prämienverbilligung bei der Krankenkasse meiner Eltern?"
    assert not any("from what age they can take over" in b for b in _topic_briefs(ipv, "de"))


# --- Mac re-test of PR 364: source IDs in the text, ordinals split as sentence ends ---------------------------------

def test_an_ordinal_does_not_end_a_sentence():
    from src.guardrails import sentences
    text = "Ab dem 18. Lebensjahr zahlen Sie selbst. Am 1. Januar gilt das. Die Franchise beträgt CHF 300. Danach 10 %."
    assert sentences(text) == ["Ab dem 18. Lebensjahr zahlen Sie selbst.", "Am 1. Januar gilt das.",
                               "Die Franchise beträgt CHF 300.", "Danach 10 %."]


def test_source_ids_in_brackets_are_dropped_from_any_answer(monkeypatch):
    monkeypatch.setenv("RETRIEVAL", "off")
    text = ("Mit 18 Jahren sind Sie volljährig (law-zgb-art-12-14). Kinder bis 18 Jahre zahlen keine ordentliche "
            "Franchise und höchstens CHF 350 Selbstbehalt pro Jahr (bag-kostenbeteiligung, law-kvg-art-64). Den "
            "Rest klärt der CSS-Kundenservice [css-kontakt-medizinischer-rat].")

    def llm(messages, schema, fast):
        if fast:
            return {"question": messages[-1]["content"]} if "question" in schema.get("properties", {}) else \
                {"needs_calculation": False, "bill": None, "deductible": None}
        return {"answer_text": text, "sources": ["law-zgb-art-12-14", "bag-kostenbeteiligung"], "assumptions": [],
                "not_covered": False}

    router = lambda t, h=None: SimpleNamespace(label="answer", abstain=False, confidence=0.9, rule=None)  # noqa: E731
    answer = respond(WIDGET_TURNS[2], "de", [], llm=llm, router=router)["answer"]
    assert answer["route"] == "explain", answer
    for sid in ("law-zgb-art-12-14", "bag-kostenbeteiligung", "law-kvg-art-64", "css-kontakt-medizinischer-rat"):
        assert sid not in answer["answer_text"]
    assert "volljährig." in answer["answer_text"] and "Kundenservice." in answer["answer_text"]


@pytest.mark.parametrize("lang,word", [("de", "bereits selbst versichert"), ("fr", "déjà assuré"),
                                       ("it", "già assicurato"), ("en", "already insured yourself")])
def test_the_example_sentence_is_in_the_callers_language(lang, word):
    """Mac re-test of PR 364: a German example pulled Italian and English answers into German (C-LANG)."""
    from src.answer import _topic_briefs
    text = dict(ALL)[lang] if lang != "de" else WIDGET_TURNS[2]
    brief = next(b for b in _topic_briefs(text, lang) if "from what age they can take over" in b)
    assert word in brief
    if lang != "de":
        assert "bereits selbst versichert" not in brief
