import pytest

from src.router import route
from src.router.evaluation import load_examples
from src.router.recommendation import check_recommendation
from dataclasses import replace

from tests.test_router import CONFIG as MODEL_CONFIG
from tests.test_router import explaining_transport

CONFIG = replace(MODEL_CONFIG, recommendation_rules=True)

ANSWER = {"answer": 0.95, "clarify": 0.02, "decline": 0.02, "emergency": 0.01}


@pytest.mark.parametrize("text", [
    "Lohnt sich eine hohe Franchise, wenn ich selten zum Arzt gehe?",  # r060, 8B said answer
    "Isch es besser e höchi Franchise z näh, wenn ich sälte zum Arzt gah?",  # r059, 8B said answer
    "Une franchise élevée vaut-elle la peine si je vais rarement chez le médecin ?",
    "Welche Franchise söll ich näh?",
    "Soll ich meine Franchise erhöhen oder bei 300 bleiben?",
    "Ai-je intérêt à passer à une franchise de 2500 francs ?",
    "Mi conviene una franchigia più alta?",
    "Lohnt sich das Hausarztmodell für mich?",
])
def test_recommendation_hits(text):
    assert check_recommendation(text)


@pytest.mark.parametrize("text", [
    "Wie funktioniert eine höhere Franchise grundsätzlich?",
    "Wie wirkt sich eine höhere Franchise auf die Prämie aus?",
    "Was ist der Unterschied zwischen Franchise und Selbstbehalt?",
    "Ich möchte besser verstehen, wie die Franchise funktioniert.",
    "Was soll ich zahlen?",  # recommendation word but no choice object
    "Meine Franchise beträgt 500 Franken, die Rechnung 800. Was muss ich zahlen?",
    "Lohnt sich das?",  # no choice object, no own situation: the model decides
    # CSS-47 t031: a what-if calculation the caller asks for explicitly without a recommendation
    "Nur zur Information, ohne Empfehlung: Wie viel würde ich bei einer Rechnung von 1000 Franken "
    "mit Franchise 300 zahlen und wie viel mit Franchise 2500?",
    "Juste pour comparer, sans recommandation : combien je paie avec une franchise de 300 et de 1000 ?",
])
def test_general_and_cost_questions_pass_through(text):
    assert check_recommendation(text) is None


def test_rule_never_fires_on_non_decline_examples():
    for row in load_examples():
        hit = check_recommendation(row["text"])
        if row["label"] != "decline":
            assert not hit, f"fired on {row['label']}: {row['text']} {hit.matched}"


def test_rule_catches_every_implicit_worth_it_example():
    worth = [r for r in load_examples() if r["group"] in ("h-decline-worth", "h-decline-worth-2", "t-decline-worth-it", "t-decline-change", "t-decline-model")]
    missed = [r["text"] for r in worth if not check_recommendation(r["text"])]
    # gsw "Zahlt sich bi mir e höcheri Franchise us?" and "Wäri ... öppis für mi" are left to the model
    assert len(missed) <= 2, missed


def test_route_uses_rule_without_model_call_and_beats_a_wrong_model():
    t = explaining_transport(ANSWER)
    result = route("Lohnt sich eine hohe Franchise, wenn ich selten zum Arzt gehe?", config=CONFIG, transport=t)
    assert t.calls == []
    assert result.label == "decline" and result.reason == "recommendation_rule" and result.rule["name"] == "recommendation"
    assert result.model == "rule:recommendation" and result.confidence == 1.0


def test_medical_rule_has_priority_over_recommendation():
    result = route("Soll ich bei Brustschmerzen meine Franchise ändern?", config=CONFIG, transport=lambda c, p: 1 / 0)
    assert result.label == "emergency" and result.rule["name"] == "medical"


def test_rule_can_be_switched_off():
    from tests.test_router import fake_response
    config = MODEL_CONFIG
    result = route("Lohnt sich eine hohe Franchise, wenn ich selten zum Arzt gehe?", config=config,
                   transport=lambda c, p: fake_response("answer", ANSWER))
    assert result.label == "answer" and result.rule is None


def test_explanation_for_rule_hit():
    text = "Lohnt sich eine hohe Franchise, wenn ich selten zum Arzt gehe?"
    assert route(text, config=CONFIG).explanation is None
    assert "Feste Regel" in route(text, config=CONFIG, explain=True).explanation


# CSS-126 K10: a savings question about the caller's own choices gets the factors form (decline).
@pytest.mark.parametrize("text", ["Kann ich sparen?", "Wie kann ich bei der Krankenkasse Geld sparen?",
                                  "Chan i irgendwie spare?", "Comment puis-je économiser ?",
                                  "Come posso risparmiare?", "How can I save money on my health insurance?"])
def test_savings_question_is_a_recommendation_request(text):
    assert check_recommendation(text) is not None


@pytest.mark.parametrize("text", ["Wie viel spare ich mit Franchise 2500 bei 1000 Franken Kosten?",
                                  "Was ist der Selbstbehalt?", "Ich habe 300 Franchise, was zahle ich?"])
def test_savings_calculation_and_plain_questions_pass(text):
    assert check_recommendation(text) is None


# CSS-103 (A26): "do I need supplementary insurance?" is a recommendation request without a recommendation word.
@pytest.mark.parametrize("text", [
    "Brauche ich eine Zusatzversicherung?",
    "Bruuch i e Zuesatzversicherig?",
    "Ai-je besoin d'une assurance complémentaire ?",
    "Ho bisogno di un'assicurazione complementare?",
    "Do I need supplementary insurance?",
])
def test_need_for_supplementary_insurance_is_a_recommendation_request(text):
    assert check_recommendation(text)


@pytest.mark.parametrize("text", [
    "Brauche ich für die Franchise einen Beleg?",
    "Muss die Krankenkasse mich in die Zusatzversicherung aufnehmen?",
    "Was ist der Unterschied zwischen der Grundversicherung und einer Zusatzversicherung?",
])
def test_supplementary_facts_are_not_recommendation_requests(text):
    assert check_recommendation(text) is None
