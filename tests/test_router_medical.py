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


# --- Kids Line for children (CSS-34) -------------------------------------------------------------
@pytest.mark.parametrize(
    ("text", "lang"),
    [
        ("Mein Kind hat hohes Fieber, was soll ich tun?", "de"),
        ("Mis Chind het Fieber, was söll i mache?", "de"),
        ("Meine Tochter hat starke Bauchschmerzen, was soll ich machen?", "de"),
        ("Mein 6-jähriger Sohn hat Atemnot", "de"),
        ("Mon enfant a de la fièvre, que dois-je faire ?", "fr"),
        ("Mon bébé vomit, que faire ?", "fr"),
        ("Mio figlio ha la febbre alta, cosa devo fare?", "it"),
        ("Il mio bambino ha la febbre alta, cosa devo fare?", "it"),
    ],
)
def test_child_gets_the_kids_line(text, lang):
    hit = check_medical(text)
    assert hit is not None and hit.child, text
    assert "0800 444 333" in hit.reply and "+41 58 277 77 77" in hit.reply
    assert hit.lang == lang


@pytest.mark.parametrize(
    "text",
    ["Ich habe Fieber, was soll ich tun?", "Ich habe Brustschmerzen", "J'ai de la fièvre, que dois-je faire ?",
     "Ho la febbre, cosa devo fare?", "Seit 3 Jahren habe ich Rückenschmerzen, was soll ich tun?"],
)
def test_adult_gets_no_kids_line(text):
    hit = check_medical(text)
    assert hit is not None and not hit.child, text
    assert "0800 444 333" not in hit.reply


def test_kids_line_is_last_so_emergency_starts_with_144_and_telemedicine():
    for lang in ("de", "fr", "it"):
        reply = medical_reply("emergency", lang, child=True)
        assert reply.startswith(medical_reply("emergency", lang))
        assert reply.rstrip(".").endswith("0800 444 333")


def test_cost_question_about_a_child_still_passes_to_the_router():
    assert check_medical("Mein Kind ist krank, was kostet der Kinderarzt mit Franchise 0?") is None


@pytest.mark.parametrize(
    "text",
    ["Depuis 1 an j'ai mal au dos, que dois-je faire ?", "Depuis 3 mois j'ai de la fièvre, que faire ?",
     "Da 2 anni ho mal di schiena, cosa devo fare?", "Da 3 mesi ho la tosse, cosa devo fare?",
     "Ich habe seit 2 Monaten Husten, was soll ich tun?", "Ich ha es chli Fieber, was söll i mache?"],
)
def test_durations_are_not_ages(text):
    hit = check_medical(text)
    assert hit is not None and not hit.child, text


# Scope of CSS-34 after four review rounds: the keyword lists (_SEVERE, _SYMPTOM, _ADVICE, _COST) are
# unchanged. Every widening tried here (third-person verbs, pain compounds, cost words, "atmet nicht
# mehr", "ne respire plus") broke realistic cost questions or real medical turns. Third-person
# phrasings reach the router as before; its emergency label still adds the Kids Line in src/answer.py.
@pytest.mark.parametrize(
    "text",
    ["Mein Kind erbricht ständig, was soll ich tun?", "Mon fils tousse beaucoup, que faire ?",
     "Mein Sohn atmet nicht richtig durch die Nase, was soll ich tun?",
     "Mein Sohn hat Asthma und atmet nicht so gut. Wie viel zahle ich für den Inhalator?",
     "Mon fils ne respire plus par le nez, combien je paie pour l'opération avec une franchise de 300 francs ?"],
)
def test_third_person_symptoms_stay_with_the_router(text):
    hit = check_medical(text)
    assert hit is None or hit.severity == "medical", text


@pytest.mark.parametrize(
    ("text", "child"),
    [("Mein Sohn hat 20 Tabletten geschluckt!", True), ("Mein Kind hat 20 mg Ritalin geschluckt", True),
     ("Mein Sohn wird 18 nächste Woche und hat Fieber", True), ("Mein kleiner Bruder hat Fieber", True),
     ("Es ist 3 Uhr nachts und ich habe Brustschmerzen", False), ("Ich bin 10 Jahre bei der CSS und habe Atemnot", False),
     ("Ho mal di schiena da più di 3 mesi, cosa devo fare?", False),
     ("J'ai mal au dos depuis plus de 3 mois, que dois-je faire ?", False),
     ("Mein kleiner Finger ist gebrochen, was soll ich tun?", False), ("La mia ragazza ha la febbre, cosa devo fare?", False),
     ("Mein 30-jähriger Sohn hat hohes Fieber", False), ("Mein Sohn ist erwachsen und hat Fieber", False)],
)
def test_is_about_child_second_round(text, child):
    from src.router.medical import is_about_child
    assert is_about_child(text) is child, text


def test_pill_count_is_not_an_adult_age():
    from src.router.medical import is_about_child
    assert is_about_child("Mein Sohn hat 20 Dafalgan Tabletten geschluckt, was muss ich zahlen?")
    assert not is_about_child("Mein Sohn, 30, hat Fieber")


@pytest.mark.parametrize(
    ("text", "child"),
    [("Der Kleine hat 40 Fieber, was soll ich tun?", True), ("Mon petit a de la fièvre", True),
     ("La mia piccola ha la febbre alta", True), ("Die kleine Wunde blutet", False),
     ("Mon petit doigt est cassé", False), ("Le petit déjeuner me donne la nausée", False)],
)
def test_little_one(text, child):
    from src.router.medical import is_about_child
    assert is_about_child(text) is child, text
