"""Chart data in the answer JSON (CSS-82, src/chart.py): numbers from the calculator, type chosen by the route."""

from decimal import Decimal

import pytest

from src.answer import respond
from src.answer_eval import chart_failures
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
                               "kind": False, "satz": 0.1, "franchise_offen_vorher": 300,
                               "selbstbehalt_offen_vorher": 700}
    assert "spitalbeitrag" not in answer["chart"]  # no hospital stay named


# --- CSS-87: hospital contribution and the slider inputs ------------------------------------------
def test_split_carries_the_balances_before_the_bill_for_the_slider():
    calc = calculate(bill=1000, deductible=500, deductible_used=400, copay_used=100).as_dict()
    chart = split_chart(calc, 500)
    assert chart["franchise_offen_vorher"] == 100 and chart["selbstbehalt_offen_vorher"] == 600
    assert chart["satz"] == 0.1


def test_split_with_a_hospital_stay_has_its_own_block():
    calc = calculate(bill=8000, deductible=300, hospital_days=4).as_dict()
    chart = split_chart(calc, 300)
    assert (chart["franchise"], chart["selbstbehalt"], chart["spitalbeitrag"], chart["versicherung"]) == (300, 700, 60, 6940)
    assert chart["selbst_bezahlt"] == 1060 and chart["spital_tage"] == 4 and chart["spital_tagesbeitrag"] == 15
    assert chart["spital_befreit"] is None
    assert chart["franchise"] + chart["selbstbehalt"] + chart["spitalbeitrag"] + chart["versicherung"] == chart["rechnung"]


@pytest.mark.parametrize(("kwargs", "reason"), [
    (dict(bill=4000, deductible=300, hospital_days=2, hospital_exempt="ausbildung"), "ausbildung"),
    (dict(bill=4000, deductible=0, hospital_days=2, is_child=True), "kind"),
])
def test_split_hospital_exempt(kwargs, reason):
    chart = split_chart(calculate(**kwargs).as_dict(), kwargs["deductible"], kwargs.get("is_child", False))
    assert chart["spitalbeitrag"] == 0 and chart["spital_befreit"] == reason
    assert chart["selbst_bezahlt"] == chart["franchise"] + chart["selbstbehalt"]


HOSPITAL = "Ich war 5 Tage im Spital. Die Rechnung ist 8000 Franken, meine Franchise 300. Was zahle ich?"
CALC_HOSPITAL = {"needs_calculation": True, "bill": 8000, "deductible": 300, "deductible_used": None, "copay_used": None}
GOOD_HOSPITAL = {
    "answer_text": ("Sie zahlen CHF 1'060 selbst: CHF 300 Franchise, CHF 700 Selbstbehalt und CHF 60 Spitalbeitrag "
                    "für 4 Tage. Die Versicherung zahlt CHF 6'940."),
    "sources": ["bag-kostenbeteiligung"], "assumptions": [], "uncertainty": None, "not_covered": False,
}


def test_hospital_answer_through_the_pipeline():
    answer = respond(HOSPITAL, "de", llm=llm(CALC_HOSPITAL, GOOD_HOSPITAL), router=router("answer"))["answer"]
    assert answer["route"] == "calculate"
    assert [r["step"] for r in answer["calculation"]][2] == "Spitalbeitrag"
    assert [r["chf"] for r in answer["calculation"]] == [300, 700, 60, 1060, 6940]
    assert answer["chart"]["spitalbeitrag"] == 60 and answer["chart"]["spital_tage"] == 4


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


# --- CSS-86: chart numbers = calculator = text, no chart on other routes, no Franchise comparison --------
def _chf(value) -> str:
    """CHF as the answer text writes it: 1'060, 70."""
    return f"{int(value):,}".replace(",", "'")


@pytest.mark.parametrize(("bill", "deductible"), [(200, 300), (1000, 300), (3000, 1500), (12000, 2500)])
def test_split_chart_equals_calculator_table_and_text(bill, deductible):
    """The bar, the calculation table and the text show the same numbers, all from the calculator."""
    calc = calculate(bill=bill, deductible=deductible).as_dict()
    text = (f"Sie zahlen CHF {_chf(Decimal(calc['insured_pays']))} selbst: CHF {_chf(Decimal(calc['deductible_part']))} "
            f"Franchise und CHF {_chf(Decimal(calc['copay_part']))} Selbstbehalt. "
            f"Die Versicherung zahlt CHF {_chf(Decimal(calc['insurer_pays']))}.")
    good = {"answer_text": text, "sources": ["bag-kostenbeteiligung"], "assumptions": [], "uncertainty": None,
            "not_covered": False}
    args = {"needs_calculation": True, "bill": bill, "deductible": deductible, "deductible_used": None, "copay_used": None}
    question = f"Meine Franchise ist {deductible} Franken und die Rechnung {bill} Franken. Wie viel zahle ich?"
    record = respond(question, "de", llm=llm(args, good), router=router("answer"))
    answer = record["answer"]
    assert answer["route"] == "calculate", answer["answer_text"]
    chart = answer["chart"]
    table = [row["chf"] for row in answer["calculation"]]
    assert table == [chart["franchise"], chart["selbstbehalt"], chart["selbst_bezahlt"], chart["versicherung"]]
    for key, calc_key in (("franchise", "deductible_part"), ("selbstbehalt", "copay_part"),
                          ("selbst_bezahlt", "insured_pays"), ("versicherung", "insurer_pays"), ("rechnung", "bill")):
        assert chart[key] == float(record["calculator_output"][calc_key]), key
        if key != "rechnung":
            assert f"CHF {_chf(chart[key])}" in answer["answer_text"], key
    assert chart["franchise_gewaehlt"] == deductible
    assert chart_failures(record) == []


def test_model_cannot_put_its_own_chart_into_the_answer():
    """Apertus writes text only: a `chart` in its JSON is replaced by the calculator's chart."""
    invented = {**GOOD_T2, "chart": {"type": "split", "rechnung": 1000, "franchise": 0, "selbst_bezahlt": 1}}
    answer = respond(T2, "de", llm=llm(CALC_T2, invented), router=router("answer"))["answer"]
    assert answer["chart"]["franchise"] == 300 and answer["chart"]["selbst_bezahlt"] == 370
    explain = {**PLAIN, "chart": {"type": "curve", "franchise": [300, 2500]}}
    text = "Was ist der Unterschied zwischen Franchise und Selbstbehalt?"
    curve = respond(text, "de", llm=llm(None, explain), router=router("answer"))["answer"]["chart"]
    assert curve["franchise"] == 300 and curve["beispiel"] is True


@pytest.mark.parametrize(("text", "label"), [
    ("Rechnig?", "clarify"),                                                  # unclear
    ("Welche Franchise soll ich wählen, 300 oder 2500?", "decline"),          # recommendation
    ("Ich habe Brustschmerzen und kriege keine Luft", "answer"),              # emergency
    ("Test, test, test", "answer"),                                           # noise
    ("asdf qwer zxcv", "clarify"),                                            # nonsense
    ("Hallo", "answer"),                                                      # greeting
])
def test_no_chart_for_clarify_decline_emergency_and_nonsense(text, label):
    record = respond(text, "de", llm=llm(None, PLAIN), router=router(label))
    answer = record["answer"]
    assert answer.get("chart") is None, (text, answer.get("route"))
    assert answer.get("route") not in ("calculate", "explain") or label == "answer"


@pytest.mark.parametrize("text", [
    "Was ist der Unterschied zwischen Franchise 300 und Franchise 2500?",
    "Wie funktioniert die Franchise? Ich habe 300, mein Kollege 2500.",
    "Quelle est la différence entre la franchise de 300 et celle de 2500 ?",
])
def test_curve_never_shows_two_franchises(text):
    """Two Franchises in the question: the curve still carries one Franchise only (G1, no comparison)."""
    chart = chart_for({"route": "explain"}, None, None, text, deductible=300)
    assert chart["type"] == "curve" and isinstance(chart["franchise"], int)
    assert not any(isinstance(v, (list, dict, tuple)) for v in chart.values())


def test_chart_values_are_numbers_never_model_text():
    """Every chart value is a number, a flag or a fixed code word: no free text that a model could write."""
    calc = calculate(bill=8000, deductible=300, hospital_days=4).as_dict()
    charts = [split_chart(calc, 300), curve_chart(), curve_chart(2500), curve_chart(is_child=True)]
    fixed_words = {"split", "curve", "ausbildung", "kind", "mutterschaft", None}
    for chart in charts:
        for key, value in chart.items():
            assert isinstance(value, (int, float, bool)) or value in fixed_words, (key, value)


@pytest.mark.parametrize(("chart", "route", "problem"), [
    ({"type": "split", "franchise": 300}, "clarify", "chart split on route clarify"),
    ({"type": "curve", "franchise": 300}, "calculate", "chart curve on route calculate"),
    ({"type": "curve", "franchise": [300, 2500]}, "explain", "chart compares Franchises"),
    ({"type": "curve", "franchise": 300, "vergleich_2500": 1}, "explain", "chart compares Franchises"),
])
def test_eval_chart_check_flags_wrong_charts(chart, route, problem):
    assert problem in chart_failures({"answer": {"route": route, "chart": chart}})


def test_eval_chart_check_compares_with_the_calculator():
    record = respond(T2, "de", llm=llm(CALC_T2, GOOD_T2), router=router("answer"))
    assert chart_failures(record) == []
    record["answer"]["chart"] = {**record["answer"]["chart"], "selbst_bezahlt": 999}
    assert any("selbst_bezahlt" in f for f in chart_failures(record))


# One eval case per chart type (CSS-86): a bill calculation gets a split bar, an explainer question a curve.
EVAL_CASES = [
    ("bill calculation", T2, CALC_T2, GOOD_T2, "answer", "split"),
    ("explainer question", "Was ist der Unterschied zwischen Franchise und Selbstbehalt?", None, PLAIN, "answer", "curve"),
]


@pytest.mark.parametrize(("case", "text", "calc", "good", "label", "chart_type"), EVAL_CASES, ids=[c[0] for c in EVAL_CASES])
def test_eval_case_per_chart_type(case, text, calc, good, label, chart_type):
    record = respond(text, "de", llm=llm(calc, good), router=router(label))
    assert record["answer"]["chart"]["type"] == chart_type
    assert chart_failures(record) == []
