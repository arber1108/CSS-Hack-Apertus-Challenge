"""Chart data in the answer JSON (CSS-82, src/chart.py): numbers from the calculator, type chosen by the route."""

import re
from decimal import Decimal
from pathlib import Path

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


# --- CSS-87: more chart scenarios (year bar, age-group curves, maternity timeline) --------------------------
from src.calculator import year_status  # noqa: E402
from src.chart import (age_chart, is_age_question, is_max_question, is_maternity_question,  # noqa: E402
                       maternity_chart, year_chart)
from src.answer_eval import CHART_FOR_ROUTE  # noqa: E402


def test_year_status_counts_the_franchise_first():
    year = year_status(1000, 1200)
    assert (year.annual_max, year.deductible_used, year.copay_used, year.remaining) == (1700, 1000, 200, 500)
    assert year_status(300, None).paid is None and year_status(0, None, is_child=True).annual_max == 350
    with pytest.raises(ValueError):
        year_status(300, 1001)  # more than Franchise + cap
    with pytest.raises(ValueError):
        year_status(350)  # no such Franchise


def test_year_chart_example_own_franchise_and_paid():
    assert year_chart() == {"type": "jahr", "franchise": 300, "max_selbstbehalt": 700, "max_selbst_bezahlt": 1000,
                            "franchise_bisher": None, "selbstbehalt_bisher": None, "bisher_bezahlt": None,
                            "noch_offen": None, "beispiel": True, "kind": False}
    own = year_chart(1000, paid=450)
    assert (own["max_selbst_bezahlt"], own["franchise_bisher"], own["selbstbehalt_bisher"], own["noch_offen"]) == \
        (1700, 450, 0, 1250) and own["beispiel"] is False
    child = year_chart(is_child=True)
    assert child["franchise"] == 0 and child["max_selbst_bezahlt"] == 350
    assert year_chart(paid=450)["bisher_bezahlt"] is None  # paid belongs to an own Franchise, never to the example


def test_split_gets_the_year_keys_only_when_earlier_bills_were_named():
    calc = calculate(bill=1000, deductible=500, deductible_used=400, copay_used=100).as_dict()
    chart = split_chart(calc, 500, False, 400, 100)
    assert (chart["franchise_bisher"], chart["selbstbehalt_bisher"], chart["jahr_bisher"], chart["jahr_rechnung"],
            chart["max_selbst_bezahlt"], chart["jahr_offen"]) == (400, 100, 500, 190, 1200, 510)
    # what is open after this bill = maximum - before - this bill = the calculator's two open amounts
    assert chart["jahr_offen"] == chart["franchise_offen"] + chart["selbstbehalt_offen"]
    plain = split_chart(calculate(bill=1000, deductible=300).as_dict(), 300)
    assert not {"franchise_bisher", "jahr_offen", "max_selbst_bezahlt"} & plain.keys()


def test_split_year_keys_through_the_pipeline():
    text = "Meine Franchise ist 500 Franken, davon habe ich schon 400 Franken bezahlt. Neue Rechnung 1000 Franken."
    args = {"needs_calculation": True, "bill": 1000, "deductible": 500, "deductible_used": 400, "copay_used": None}
    good = {"answer_text": "Sie zahlen CHF 190 selbst: CHF 100 Franchise und CHF 90 Selbstbehalt. Die Versicherung zahlt CHF 810.",
            "sources": ["bag-kostenbeteiligung"], "assumptions": [], "uncertainty": None, "not_covered": False}
    record = respond(text, "de", llm=llm(args, good), router=router("answer"))
    chart = record["answer"]["chart"]
    assert record["answer"]["route"] == "calculate", record["answer"]["answer_text"]
    assert (chart["franchise_bisher"], chart["selbstbehalt_bisher"], chart["jahr_rechnung"], chart["jahr_offen"]) == \
        (400, 0, 190, 610)
    assert chart_failures(record) == []


def test_age_chart_has_the_ordinary_franchise_of_each_group_only():
    chart = age_chart()
    assert (chart["erwachsene_franchise"], chart["erwachsene_max"], chart["erwachsene_kosten_bis_max"]) == (300, 1000, 7300)
    assert (chart["kinder_franchise"], chart["kinder_max"], chart["kinder_kosten_bis_max"]) == (0, 350, 3500)
    assert chart["beispiel"] is True
    # the caller's own Franchise never enters the age chart: two age groups, not two Franchises to choose from
    text = "Was ist der Unterschied bei Franchise und Selbstbehalt zwischen Kindern und Erwachsenen?"
    assert chart_for({"route": "explain"}, None, None, text, deductible=2500) == chart


def test_maternity_chart_is_the_law():
    assert maternity_chart() == {"type": "mutterschaft", "befreit_ab_woche_bisher": 13, "befreit_ab_woche_neu": 1,
                                 "neue_regel_ab_jahr": 2027, "wochen_nach_geburt": 8, "geburt_woche": 40}


@pytest.mark.parametrize(("text", "expected"), [
    ("Wie viel muss ich im Jahr maximal selber zahlen?", True),
    ("Wie viel zahle ich höchstens mit Franchise 1000?", True),
    ("Wie hoch ist der maximale Selbstbehalt?", True),
    ("Combien je paie au maximum par année ?", True),
    ("Quanto pago al massimo all'anno?", True),
    ("How much do I pay at most in a year?", True),
    ("Der Selbstbehalt ist maximal 1000 Franken im Jahr, richtig?", False),          # states its own maximum
    ("Ich habe das Multimed-Modell. Wie viel zahle ich maximal?", False),           # model with its own cap
    ("Wie viel zahle ich maximal bei 40 Prozent Selbstbehalt auf Medikamente?", False),
    ("Wie viel zahle ich im Spital höchstens?", False),                              # hospital contribution has no cap
    ("Wie viel zahlen wir maximal für zwei Kinder zusammen?", False),                # family rule (KVV Art. 93)
    ("Gibt es eine Grenze für den Selbstbehalt?", False),                            # no how-much word: curve, as today
    ("Wie viel Prämie zahle ich maximal?", False),                                   # premiums are not in the bar
])
def test_max_questions(text, expected):
    assert is_max_question(text, 1000 if "1000?" in text else None) is expected


@pytest.mark.parametrize(("text", "expected"), [
    ("Ich bin schwanger. Muss ich für die Kontrolluntersuchungen auch Franchise und Selbstbehalt zahlen?", True),
    ("Je suis enceinte, est-ce que je dois payer la franchise ?", True),
    ("Sono incinta, devo pagare l'aliquota?", True),
    ("I'm pregnant, do I pay the deductible?", True),
    ("Mein Geburtstag ist morgen, was kostet die Franchise?", False),
    ("Ich bin schwanger.", False),  # nothing about costs
    ("Muss ich in der Schwangerschaft weiter Prämie zahlen?", False),  # premium, not cost sharing
    ("Schwanger: zahle ich Prämie und Franchise?", True),
])
def test_maternity_questions(text, expected):
    assert is_maternity_question(text) is expected


@pytest.mark.parametrize(("text", "expected"), [
    ("Was ist der Unterschied bei der Franchise zwischen Kindern und Erwachsenen?", True),
    ("Quelle est la différence entre enfants et adultes pour la franchise ?", True),
    ("Children and adults: how does the deductible work?", True),
    ("Wie funktioniert der Selbstbehalt bei meinem Kind?", False),  # one group: the child curve, as today
    ("Und bei Kindern?", False),
    ("Zahlen Kinder und junge Erwachsene in Ausbildung einen Spitalbeitrag?", False),  # hospital contribution
    ("Zahlen Kinder weniger Prämie als Erwachsene?", False),                          # premiums
])
def test_age_questions(text, expected):
    assert is_age_question(text) is expected


@pytest.mark.parametrize(("text", "chart_type"), [
    ("Ich bin schwanger. Muss ich für die Kontrolluntersuchungen auch Franchise und Selbstbehalt zahlen?", "mutterschaft"),
    ("Was ist der Unterschied bei Franchise und Selbstbehalt zwischen Kindern und Erwachsenen?", "alter"),
    ("Wie viel muss ich im Jahr maximal selber zahlen?", "jahr"),
    ("Was ist der Unterschied zwischen Franchise und Selbstbehalt?", "curve"),
    ("Wie lange dauert eine Rückerstattung?", None),
])
def test_explain_route_picks_one_chart(text, chart_type):
    chart = chart_for({"route": "explain"}, None, None, text)
    assert (chart or {}).get("type") == chart_type
    assert chart_type is None or chart_type in CHART_FOR_ROUTE["explain"]


@pytest.mark.parametrize("route", ["recommendation_redirect", "clarify", "handover", "medical_referral", "calculate"])
@pytest.mark.parametrize("text", [
    "Ich bin schwanger. Muss ich Franchise und Selbstbehalt zahlen?",
    "Was ist der Unterschied bei der Franchise zwischen Kindern und Erwachsenen?",
    "Wie viel muss ich im Jahr maximal selber zahlen?",
])
def test_new_charts_never_on_other_routes(route, text):
    assert chart_for({"route": route}, None, None, text) is None


def test_year_bar_uses_the_context_bar_only_for_its_own_franchise():
    text = "Wie viel muss ich im Jahr maximal selber zahlen?"
    answer = respond(text, "de", profile=Profile(deductible=1000, paid=Decimal(450)), llm=llm(None, PLAIN),
                     router=router("answer"))["answer"]
    assert answer["route"] == "explain" and answer["chart"]["type"] == "jahr"
    assert (answer["chart"]["franchise"], answer["chart"]["bisher_bezahlt"], answer["chart"]["noch_offen"]) == (1000, 450, 1250)
    said = respond("Mit Franchise 2500: wie viel muss ich maximal selber zahlen?", "de",
                   profile=Profile(deductible=1000, paid=Decimal(450)), llm=llm(None, PLAIN), router=router("answer"))
    chart = said["answer"]["chart"]
    assert chart["franchise"] == 2500 and chart["bisher_bezahlt"] is None  # the bar's 450 belong to 1000


DATA = Path(__file__).resolve().parents[1] / "data"
# The ten CSS questions (ground truth, DE and FR as written in data_description.md) and the STT transcripts.
CSS_QUESTIONS = re.findall(r"\*\*Kundenfrage[^*]*\*\* „(.+?)“", (DATA / "data_description.md").read_text(encoding="utf-8"))
CSS_TRANSCRIPTS = [p.read_text(encoding="utf-8") for p in sorted(DATA.glob("[01][0-9]_*.txt"))]


@pytest.mark.parametrize("text", CSS_QUESTIONS + CSS_TRANSCRIPTS)
def test_css_cases_keep_their_chart(text):
    """None of the new detectors fires on the CSS cases, so their charts stay as they were before CSS-87."""
    assert not is_maternity_question(text) and not is_age_question(text) and not is_max_question(text)
    chart = chart_for({"route": "explain"}, None, None, text)
    assert chart is None or chart["type"] == "curve"


def test_css_questions_were_found():
    assert len(CSS_QUESTIONS) == 12 and len(CSS_TRANSCRIPTS) == 10  # 10 cases, the two French ones also in German


@pytest.mark.parametrize(("chart", "route", "problem"), [
    ({"type": "alter", "erwachsene_franchise": 2500, "kinder_franchise": 0, "erwachsene_max_selbstbehalt": 700,
      "kinder_max_selbstbehalt": 350, "satz": 0.1}, "explain", "erwachsene_franchise 2500 is not the ordinary 300"),
    ({**maternity_chart(), "befreit_ab_woche_bisher": 12}, "explain", "befreit_ab_woche_bisher 12 != law 13"),
    ({**year_chart(1000, paid=450), "noch_offen": 1000}, "explain", "chart year open 1000 != maximum - paid 1250.0"),
    ({**year_chart(), "max_selbst_bezahlt": 900}, "explain", "chart max_selbst_bezahlt 900 != Franchise + cap"),
    (year_chart(), "calculate", "chart jahr on route calculate"),
])
def test_eval_chart_check_flags_wrong_new_charts(chart, route, problem):
    assert any(problem in f for f in chart_failures({"answer": {"route": route, "chart": chart}})), \
        chart_failures({"answer": {"route": route, "chart": chart}})


def test_new_chart_values_are_numbers_never_model_text():
    calc = calculate(bill=1000, deductible=500, deductible_used=400, copay_used=100).as_dict()
    charts = [year_chart(), year_chart(1000, paid=450), age_chart(), maternity_chart(), split_chart(calc, 500, False, 400, 100)]
    fixed_words = {"split", "jahr", "alter", "mutterschaft", None}
    for chart in charts:
        assert chart_failures({"answer": {"route": "calculate" if chart["type"] == "split" else "explain", "chart": chart}}) == []
        for key, value in chart.items():
            assert isinstance(value, (int, float, bool)) or value in fixed_words, (key, value)
