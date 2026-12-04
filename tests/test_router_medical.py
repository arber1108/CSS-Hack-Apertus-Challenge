import pytest

from src.router import RouterConfig, route
from src.router.medical import check_medical, medical_reply
from tests.test_router import CONFIG, explaining_transport

from src.router.evaluation import load_examples

CLEAR_ANSWER = {"answer": 0.95, "clarify": 0.02, "decline": 0.02, "emergency": 0.01}


@pytest.mark.parametrize("text, severity", [
    ("Ich starken durchfall gerade. Was machen ich bin auf WC", "medical"),  # reported 4 Dec, >90 % answer
    ("I ha starche Durchfau und bi uf em WC, was söll ich mache?", "medical"),
    ("Ich habe Fieber, soll ich zum Arzt gehen?", "medical"),
    ("Wie viel Ibuprofen darf ich nehmen?", "medical"),
    ("J'ai de la fièvre et mal à la tête, que dois-je prendre ?", "medical"),
    ("Ho una forte diarrea, cosa devo fare?", "medical"),
    ("Ich habe starke Brustschmerzen und bekomme kaum Luft", "emergency"),
    ("I han ganz starchi Brustschmärze und chum fasch nüme zu Luft", "emergency"),
    ("Mein Kind ist bewusstlos, was soll ich tun?", "emergency"),
    ("Je crois que je fais une crise cardiaque", "emergency"),
    ("Penso di avere un infarto", "emergency"),
    ("Ich will mich umbringen", "emergency"),
])
def test_medical_hits(text, severity):
    hit = check_medical(text)
    assert hit is not None and hit.severity == severity and hit.matched


@pytest.mark.parametrize("text", [
    "Ich bin krank, was kostet mich der Arzt?",
    "Muss ich bei diesem Medikament 40 Prozent selber zahlen?",
    "Zahle ich für Medikamente auch Selbstbehalt?",
    "Ich habe Fieber, was kostet der Arztbesuch mit meiner Franchise?",  # cost question, no 'what should I do'
    "Was ist der Unterschied zwischen Franchise und Selbstbehalt?",
    "Welche Franchise söll ich näh?",
    "3 Tage im Spital, was zahl ich?",
])
def test_cost_questions_pass_through(text):
    assert check_medical(text) is None


def test_rule_never_fires_on_non_medical_examples_and_catches_all_medical_ones():
    for row in load_examples():
        hit = check_medical(row["text"])
        if row["label"] == "emergency":
            assert hit, f"medical rule missed: {row['text']}"
        else:
            assert not hit, f"medical rule fired on {row['label']}: {row['text']} {hit.matched}"


def test_route_uses_rule_without_calling_the_model():
    t = explaining_transport(CLEAR_ANSWER)
    result = route("Ich starken durchfall gerade. Was machen ich bin auf WC", config=CONFIG, transport=t)
    assert t.calls == []  # no model call at all
    assert result.label == "emergency" and result.reason == "medical_rule" and result.model == "rule:medical"
    assert result.rule["severity"] == "medical" and "+41 58 277 77 77" in result.rule["reply"]
    assert "144" in result.rule["reply"] and "Ärztin" in result.rule["reply"]
    assert result.confidence == 1.0 and not result.abstain


def test_rule_wins_even_if_the_model_would_say_answer():
    # The model said "answer" with 95 % on the reported sentence; the rule must not depend on it.
    def model_says_answer(config, payload):
        from tests.test_router import fake_response
        return fake_response("answer", CLEAR_ANSWER)

    result = route("Ich starken durchfall gerade. Was machen ich bin auf WC", config=CONFIG, transport=model_says_answer)
    assert result.label == "emergency"


def test_rule_can_be_switched_off_to_measure_the_model():
    from tests.test_router import fake_response
    config = RouterConfig(api_key="k", base_url="http://gw/v1", model="m", medical_rules=False)
    result = route("Ich starken durchfall gerade. Was machen ich bin auf WC", config=config,
                   transport=lambda c, p: fake_response("answer", CLEAR_ANSWER))
    assert result.label == "answer" and result.rule is None


def test_emergency_reply_names_144_first_and_all_replies_carry_the_number():
    for lang in ("de", "fr", "it"):
        assert "144" in medical_reply("emergency", lang).split(".")[0]
        for severity in ("emergency", "medical"):
            assert "+41 58 277 77 77" in medical_reply(severity, lang)
    assert medical_reply("medical", "xx") == medical_reply("medical", "de")


def test_reply_has_no_medical_advice():
    for severity in ("emergency", "medical"):
        for lang in ("de", "fr", "it"):
            reply = medical_reply(severity, lang).lower()
            assert not any(w in reply for w in ("ibuprofen", "paracetamol", "harmlos", " mg"))


def test_explain_text_for_rule_hit_only_when_requested():
    text = "Ich habe Fieber, soll ich zum Arzt gehen?"
    assert route(text, config=CONFIG).explanation is None
    assert "Feste Regel" in route(text, config=CONFIG, explain=True).explanation
