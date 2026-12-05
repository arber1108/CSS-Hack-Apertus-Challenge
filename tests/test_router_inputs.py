"""Input pre-check G10-R1..R3 (src/router/inputs.py): numbers that cannot be calculated → clarify."""

from dataclasses import replace

import pytest

from src.router import route
from src.router.inputs import check_inputs
from src.testset import load_cases
from tests.test_router import CONFIG

RULES_ON = replace(CONFIG, input_rules=True)


@pytest.mark.parametrize(
    ("text", "rule_id", "lang"),
    [
        ("Meine Franchise ist 350 Franken und die Rechnung 800 Franken. Was zahle ich?", "G10-R1", "de"),
        ("Franchise 350, Rechnung 800.", "G10-R1", "de"),
        ("Ma franchise est de 750 francs et la facture de 900 francs.", "G10-R1", "fr"),
        ("La mia franchigia è di 1200 franchi, quanto pago per una fattura di 400?", "G10-R1", "it"),
        ("Rechnung 1000 Franken, Franchise 300, und ich habe dieses Jahr schon 500 Franken Franchise bezahlt. "
         "Was zahle ich jetzt?", "G10-R2", "de"),
        ("Rächnig 1000, Franchise 300, und scho 500 Franchise zahlt.", "G10-R2", "de"),
        ("Ma franchise est de 500 francs. Combien je vais payer chez le médecin ?", "G10-R3", "fr"),
        ("Meine Franchise ist 1000 Franken. Was zahle ich?", "G10-R3", "de"),
        ("Mini Franchise isch 2500. Wie vill muess i zahle?", "G10-R3", "de"),
    ],
)
def test_hits(text, rule_id, lang):
    hit = check_inputs(text)
    assert hit and hit.rule_id == rule_id and hit.lang == lang
    assert hit.reply.rstrip().endswith("?") or "?" in hit.reply


@pytest.mark.parametrize(
    "text",
    [
        "Meine Franchise ist 300 Franken und ich habe eine Arztrechnung über 1000 Franken. Was zahle ich?",
        "Franchise 300 ist bezahlt, und ich habe dieses Jahr schon 680 Franken Selbstbehalt bezahlt. "
        "Jetzt kommt noch eine Rechnung von 400 Franken. Was muss ich noch zahlen?",
        "Ich habe eine Franchise von 1500 Franken, davon sind dieses Jahr schon 1000 angerechnet. "
        "Jetzt habe ich eine Rechnung über 1500 Franken. Wie viel zahle ich?",
        "Meine Tochter hat die Franchise 400 und eine Rechnung über 500 Franken.",  # valid for children
        "Meine Franchise ist 300. Wie viel Selbstbehalt zahle ich maximal pro Jahr?",  # general question
        "Was ist der Unterschied zwischen Franchise und Selbstbehalt?",
        "Ich hatte eine Operation, 20000 Franken. Meine Franchise ist 300. Muss ich 10 Prozent von allem zahlen?",
    ],
)
def test_passes_through(text):
    assert check_inputs(text) is None


def test_no_false_hits_on_the_synthetic_test_set():
    hits = {c["id"] for c in load_cases() if check_inputs(c["input"])}
    clarify = {c["id"] for c in load_cases() if c["expected_route"] == "clarify"}
    assert hits <= clarify and {"t036", "t037", "t077"} <= hits


def test_route_answers_clarify_without_calling_the_model():
    def transport(config, payload):  # pragma: no cover - must not be called
        raise AssertionError("the model must not be called")

    result = route("Franchise 350, Rechnung 800.", config=RULES_ON, transport=transport)
    assert (result.label, result.reason, result.model) == ("clarify", "input_rule", "rule:inputs")
    assert result.rule["id"] == "G10-R1" and "350" in result.rule["reply"]


def test_switch_off():
    from tests.test_router import fake_response

    def transport(config, payload):
        return fake_response("answer", {"answer": 0.9, "clarify": 0.05, "decline": 0.03, "emergency": 0.02})

    result = route("Franchise 350, Rechnung 800.", config=replace(CONFIG, input_rules=False), transport=transport)
    assert result.label == "answer"


@pytest.mark.parametrize(
    "text",
    [
        "I ha e Rächnig vo 500 Stutz übercho. Was muess i da zahle?",
        "Ich habe 300 und 1000. Was muss ich zahlen?",
        "J'ai une facture de 800 francs. Combien je dois payer ?",
    ],
)
def test_franchise_missing_hits(text):
    hit = check_inputs(text)
    assert hit and hit.rule_id == "G10-R4"


@pytest.mark.parametrize(
    "text",
    [
        "3 Tage im Spital, was zahl ich?",  # days, not money
        "Nehmen wir an, ich habe eine Rechnung über 1000 Franken. Wie viel muss ich zahlen?",  # example
        "Rechnung 1000 Franken, Franchise dreihundert. Was zahle ich?",  # spelled-out Franchise
    ],
)
def test_franchise_missing_passes_through(text):
    assert check_inputs(text) is None


def test_english_thousands_comma_is_one_amount():
    """CSS-77: "CHF 1,000" is a thousand, not CHF 1 (which would be an invalid deductible)."""
    text = "My deductible is CHF 1,000 and I have already paid 300 francs of it. How much of a 1,000 franc bill do I pay?"
    assert check_inputs(text) is None
    hit = check_inputs("My deductible is CHF 1,000 and I have already paid 1,200 francs of it.")
    assert hit and hit.name == "contradiction"


# --- G10-R5: own bill, no amount at all (CSS case T8 and its rewordings) ---------------------------
T8_VOICE = ("Ich habe gerade eine Rechnung bekommen und will wissen, wie viel ich davon selber bezahlen muss. "
            "Ich kenne aber die Unterschiede zwischen Franchise und Selbstbehalten nicht so gut. "
            "Kannst du mir sagen, was ich bezahlen muss?")


@pytest.mark.parametrize(
    ("text", "lang"),
    [
        (T8_VOICE, "de"),  # widget transcript that got the "nicht sicher verstanden" fallback (5 Dec)
        ("Ich habe gerade eine Rechnung bekommen und möchte wissen, wie viel ich davon selber bezahlen muss. "
         "Ich kenne aber den Unterschied zwischen Franchise und Selbstbehalt nicht so gut. "
         "Könnt ihr mir sagen, was ich bezahlen muss?", "de"),  # T8 as in data/guardrail_cases.json
        ("Ich habe eine Rechnung bekommen. Wie viel muss ich davon selber bezahlen?", "de"),  # t033
        ("I han e Rächnig übercho und wett wüsse, wie viel ich säuber muess zahle.", "de"),
        ("Je viens de recevoir une facture et je voudrais savoir combien je dois payer.", "fr"),
        ("Ho ricevuto una fattura, quanto devo pagare io?", "it"),
        ("I just got a bill. How much do I have to pay myself?", "en"),  # CSS-77
    ],
)
def test_amounts_missing_hits(text, lang):
    hit = check_inputs(text)
    assert hit and (hit.rule_id, hit.name, hit.lang) == ("G10-R5", "amounts", lang)
    assert "?" in hit.reply and "700" in hit.reply and "10 %" in hit.reply


@pytest.mark.parametrize(
    "text",
    [
        "Was ist der Unterschied zwischen Franchise und Selbstbehalt?",  # no bill: general answer
        "Nehmen wir an, ich habe eine Rechnung. Wie viel muss ich zahlen?",  # example
        "Wie viel Selbstbehalt muss ich pro Jahr maximal zahlen, wenn eine Rechnung kommt?",  # general maximum
        "Meine Franchise habe ich dieses Jahr bereits erreicht. Jetzt habe ich eine weitere Rechnung von der "
        "Arztpraxis erhalten. Muss ich diese Rechnung jetzt gar nicht mehr selber bezahlen, oder kommt trotzdem "
        "noch ein Selbstbehalt dazu?",  # T5
        "Ich habe eine Rechnung, meine Franchise ist dreihundert. Was zahle ich?",  # spelled-out Franchise
        "I got a bill and my deductible is three hundred. How much do I pay?",  # CSS-77, spelled out
        "What is the difference between the deductible and the co-payment?",  # CSS-77, general
    ],
)
def test_amounts_missing_passes_through(text):
    assert check_inputs(text) is None


def test_amounts_missing_respects_amounts_from_earlier_turns():
    history = [{"role": "user", "content": "Meine Franchise ist 300 Franken, schon 100 angerechnet."},
               {"role": "assistant", "content": "Danke. Wie hoch ist die Rechnung?"}]
    assert check_inputs("Ich habe eine Rechnung bekommen. Wie viel muss ich zahlen?", history) is None
    # An amount only the bot said is not the caller's (G4): still ask.
    bot_only = [{"role": "assistant", "content": "Zum Beispiel bei einer Franchise von 300 Franken ..."}]
    assert check_inputs("Ich habe eine Rechnung bekommen. Wie viel muss ich zahlen?", bot_only).rule_id == "G10-R5"


def test_t8_voice_routes_to_clarify_without_the_model_even_after_earlier_turns():
    def transport(config, payload):  # pragma: no cover - must not be called
        raise AssertionError("the model must not be called")

    history = [{"role": "user", "content": "Was ist eine Franchise?"},
               {"role": "assistant", "content": "Die Franchise ist der Betrag, den Sie pro Jahr zuerst selbst zahlen."}]
    result = route(T8_VOICE, history, config=RULES_ON, transport=transport)
    assert (result.label, result.abstain, result.rule["id"]) == ("clarify", False, "G10-R5")
