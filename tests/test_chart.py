"""Chart data in the answer JSON (CSS-82, src/chart.py): numbers from the calculator, type chosen by the route."""

import pytest

from src.answer import respond
from src.calculator import calculate
from src.chart import chart_for, curve_chart, is_curve_question, split_chart
from src.profile import Profile
from tests.test_answer import CALC_T2, GOOD_T2, T2, llm, router


@pytest.mark.parametrize(
    ("case", "kwargs", "expected"),
    [
        ("Franchise not reached", dict(bill=200, deductible=300),
         dict(rechnung=200, franchise=200, selbstbehalt=0, versicherung=0, selbst_bezahlt=200, franchise_offen=100,
              selbstbehalt_offen=700)),
        ("Franchise reached on this bill", dict(bill=800, deductible=300),
         dict(rechnung=800, franchise=300, selbstbehalt=50, versicherung=450, selbst_bezahlt=350, franchise_offen=0,
              selbstbehalt_offen=650)),
        ("Franchise partly used before", dict(bill=1000, deductible=500, deductible_used=400),
         dict(rechnung=1000, franchise=100, selbstbehalt=90, versicherung=810, franchise_offen=0)),
        ("cap reached", dict(bill=10000, deductible=300, copay_used=650),
         dict(rechnung=10000, franchise=300, selbstbehalt=50, versicherung=9650, selbstbehalt_offen=0)),
        ("cents", dict(bill=1234.5, deductible=300),
         dict(selbstbehalt=93.45, versicherung=841.05)),
    ],
)
def test_split_copies_the_calculator(case, kwargs, expected):
    calc = calculate(**kwargs).as_dict()
    chart = split_chart(calc, kwargs["deductible"])
    assert chart["type"] == "split" and chart["max_selbstbehalt"] == 700 and chart["kind"] is False
    assert chart["franchise_gewaehlt"] == kwargs["deductible"]
    for key, value in expected.items():
        assert chart[key] == value, (case, key)
    assert chart["franchise"] + chart["selbstbehalt"] + chart["versicherung"] == pytest.approx(chart["rechnung"])


def test_split_for_a_child_uses_the_child_cap():
    calc = calculate(bill=5000, deductible=0, is_child=True).as_dict()
    chart = split_chart(calc, 0, is_child=True)
    assert chart["max_selbstbehalt"] == 350 and chart["selbstbehalt"] == 350 and chart["kind"] is True


def test_curve_example_and_own_franchise():
    assert curve_chart() == {"type": "curve", "franchise": 300, "satz": 0.1, "max_selbstbehalt": 700,
                             "kosten_bis_max": 7300, "max_selbst_bezahlt": 1000, "beispiel": True, "kind": False}
    own = curve_chart(2500)
    assert own["franchise"] == 2500 and own["beispiel"] is False and own["kosten_bis_max"] == 9500
    child = curve_chart(is_child=True)
    assert child["franchise"] == 0 and child["max_selbstbehalt"] == 350 and child["kosten_bis_max"] == 3500
    with pytest.raises(ValueError):
        curve_chart(350)


@pytest.mark.parametrize("text", [
    "Was ist der Unterschied zwischen Franchise und Selbstbehalt?",
    "Wie funktioniert die Franchise?",
    "Quelle est la différence entre la franchise et la quote-part ?",
    "Come funziona la franchigia?",
    "What is the difference between deductible and co-payment?",
])
def test_curve_questions(text):
    assert is_curve_question(text)


@pytest.mark.parametrize("text", ["Wie lange dauert eine Rückerstattung?", "Hallo", "Franchise 300"])
def test_not_curve_questions(text):
    assert not is_curve_question(text)


@pytest.mark.parametrize("route", ["recommendation_redirect", "clarify", "handover", "medical_referral"])
def test_other_routes_get_no_chart(route):
    calc = calculate(bill=800, deductible=300).as_dict()
    text = "Was ist der Unterschied zwischen Franchise und Selbstbehalt?"
    assert chart_for({"route": route}, calc, {"bill": 800, "deductible": 300}, text) is None


def test_invalid_own_franchise_falls_back_to_the_example():
    chart = chart_for({"route": "explain"}, None, None, "Wie funktioniert die Franchise?", deductible=350)
    assert chart["beispiel"] is True and chart["franchise"] == 300


# --- through the pipeline -----------------------------------------------------------------------
def test_calculated_answer_has_a_split_chart():
    answer = respond(T2, "de", llm=llm(CALC_T2, GOOD_T2), router=router("answer"))["answer"]
    assert answer["chart"] == {"type": "split", "rechnung": 1000, "franchise": 300, "selbstbehalt": 70,
                               "versicherung": 630, "selbst_bezahlt": 370, "franchise_gewaehlt": 300,
                               "franchise_offen": 0, "selbstbehalt_offen": 630, "max_selbstbehalt": 700,
                               "kind": False}


PLAIN = {"answer_text": "Zuerst zahlen Sie die Franchise. Danach 10 % Selbstbehalt.",
         "sources": ["bag-kostenbeteiligung"], "not_covered": False}


def test_explain_answer_has_a_curve_chart_with_the_picked_franchise():
    text = "Was ist der Unterschied zwischen Franchise und Selbstbehalt?"
    answer = respond(text, "de", llm=llm(None, PLAIN), router=router("answer"))["answer"]
    assert answer["route"] == "explain" and answer["chart"]["type"] == "curve" and answer["chart"]["beispiel"]
    picked = respond(text, "de", profile=Profile(deductible=1000), llm=llm(None, PLAIN), router=router("answer"))
    assert picked["answer"]["chart"]["franchise"] == 1000 and picked["answer"]["chart"]["beispiel"] is False


def test_fixed_and_failed_answers_have_chart_null():
    medical = respond("Ich habe Brustschmerzen und kriege keine Luft", "de", llm=llm(), router=router("answer"))
    assert medical["answer"]["chart"] is None
    bad = {**GOOD_T2, "answer_text": "Sie zahlen CHF 999 selbst."}
    failed = respond(T2, "de", llm=llm(CALC_T2, bad, bad), router=router("answer"))["answer"]
    assert failed["route"] == "handover" and failed["chart"] is None
    decline = respond("Welche Franchise soll ich wählen?", "de", llm=llm(None, PLAIN), router=router("decline"))
    assert decline["answer"]["chart"] is None
