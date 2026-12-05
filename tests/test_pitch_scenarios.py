"""Pitch scenarios that always show a chart (docs/pitch-chart-scenarios.md).

Each scenario runs through `respond` with the real rules before the router model (medical,
recommendation, input checks), the real calculator and `src/chart.py`. Apertus is faked: the router
says `answer`, the extractor returns the amounts the caller said, the answer is a fixed text.
"""

from types import SimpleNamespace

import pytest

from src.answer import respond
from src.profile import Profile
from src.router.inputs import check_inputs
from src.router.medical import check_medical
from src.router.recommendation import check_recommendation


def router(text, history=None):
    """The rules that run before the 8B (src/router/core.py), then `answer` as the model would."""
    if check_medical(text) or check_recommendation(text) or check_inputs(text, history):
        return SimpleNamespace(label="rule fired", abstain=False, confidence=1.0)
    return SimpleNamespace(label="answer", abstain=False, confidence=0.9)


def llm(bill, deductible, answer_text):
    calc = ({"needs_calculation": True, "bill": bill, "deductible": deductible, "deductible_used": None,
             "copay_used": None} if bill is not None else None)

    def call(messages, schema, fast):
        if fast:
            return calc or {"needs_calculation": False, "bill": None, "deductible": None}
        return {"answer_text": answer_text, "sources": ["bag-kostenbeteiligung"], "assumptions": [],
                "uncertainty": None, "not_covered": False}

    return call


CURVES = [
    ("1", "Was ist der Unterschied zwischen Franchise und Selbstbehalt?", None,
     {"franchise": 300, "beispiel": True, "kosten_bis_max": 7300, "max_selbst_bezahlt": 1000}),
    ("2", "Chönd Sie mir erkläre, wie das mit de Franchise und em Selbstbehalt funktioniert?", None,
     {"franchise": 300, "beispiel": True}),
    ("3", "Wie funktioniert der Selbstbehalt?", Profile(deductible=2500),
     {"franchise": 2500, "beispiel": False, "kosten_bis_max": 9500, "max_selbst_bezahlt": 3200}),
]

SPLITS = [
    ("4", ("Meine Franchise ist 300 Franken und ich habe eine Arztrechnung über 1'000 Franken bekommen. "
          "Wie viel zahle ich selbst und wie viel übernimmt die Versicherung?"), 1000, 300,
     "Sie zahlen CHF 370 selbst: CHF 300 Franchise und CHF 70 Selbstbehalt. Die Versicherung zahlt CHF 630.",
     {"franchise": 300, "selbstbehalt": 70, "versicherung": 630, "selbst_bezahlt": 370}),
    ("5", "I ha e Rächnig vo 1'000 Franke übercho und mini Franchise isch 300 Franke. Wie viel muess i sälber zahle?",
     1000, 300,
     "Sie zahlet CHF 370 sälber: CHF 300 Franchise und CHF 70 Selbstbehalt. D Versicherig zahlt CHF 630.",
     {"franchise": 300, "selbstbehalt": 70, "versicherung": 630, "selbst_bezahlt": 370}),
    ("6", ("Ich habe eine Arztrechnung über 200 Franken. Meine Franchise ist 300 Franken und ich habe dieses Jahr "
          "noch nichts bezahlt. Wie viel zahle ich?"), 200, 300,
     ("Sie zahlen die CHF 200 selbst, weil Ihre Franchise von CHF 300 noch nicht erreicht ist. "
     "Die Versicherung zahlt CHF 0. Offen bleiben CHF 100."),
     {"franchise": 200, "selbstbehalt": 0, "versicherung": 0, "selbst_bezahlt": 200, "franchise_offen": 100}),
    ("7", ("Ich habe eine Rechnung über 12'000 Franken und meine Franchise ist 300 Franken. "
          "Wie viel muss ich selbst bezahlen?"), 12000, 300,
     ("Sie zahlen CHF 1'000 selbst: CHF 300 Franchise und CHF 700 Selbstbehalt, das Maximum pro Jahr. "
     "Die Versicherung zahlt CHF 11'000."),
     {"franchise": 300, "selbstbehalt": 700, "versicherung": 11000, "selbst_bezahlt": 1000, "selbstbehalt_offen": 0}),
    ("8", "Ich war 5 Tage im Spital. Die Rechnung ist 8'000 Franken, meine Franchise 300. Wie viel zahle ich selbst?",
     8000, 300,
     ("Sie zahlen CHF 1'060 selbst: CHF 300 Franchise, CHF 700 Selbstbehalt und CHF 60 Spitalbeitrag für 4 Tage. "
     "Die Versicherung zahlt CHF 6'940."),
     {"franchise": 300, "selbstbehalt": 700, "versicherung": 6940, "selbst_bezahlt": 1060, "spitalbeitrag": 60, "spital_tage": 4}),
]


@pytest.mark.parametrize(("case", "text", "profile", "expected"), CURVES, ids=[c[0] for c in CURVES])
def test_curve_scenarios(case, text, profile, expected):
    answer = respond(text, "de", profile=profile, llm=llm(None, None, "Zuerst die Franchise, dann 10 % Selbstbehalt."),
                     router=router)["answer"]
    assert answer["route"] == "explain", case
    assert answer["chart"]["type"] == "curve"
    assert {k: answer["chart"][k] for k in expected} == expected


@pytest.mark.parametrize(("case", "text", "bill", "deductible", "reply", "expected"), SPLITS, ids=[s[0] for s in SPLITS])
def test_split_scenarios(case, text, bill, deductible, reply, expected):
    answer = respond(text, "de", llm=llm(bill, deductible, reply), router=router)["answer"]
    assert answer["route"] == "calculate", case
    assert answer["chart"]["type"] == "split"
    assert {k: answer["chart"][k] for k in expected} == expected


def test_a_recommendation_question_gets_no_chart():
    text = "Welche Franchise lohnt sich für mich?"
    assert check_recommendation(text)  # decline by rule before the model (G1)
    answer = respond(text, "de", llm=llm(None, None, "Zuerst die Franchise, dann 10 % Selbstbehalt."),
                     router=router)["answer"]
    assert answer["chart"] is None
