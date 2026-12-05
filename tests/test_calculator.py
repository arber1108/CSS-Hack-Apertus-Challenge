"""Tests for src/calculator.py. Expected values: see CSS-13 and docs/domain.md."""

from decimal import Decimal

import pytest

from src.calculator import CALCULATOR_TOOL, ImpossibleInput, calculate, impossible_input, run_tool

D = Decimal


@pytest.mark.parametrize(
    ("case", "kwargs", "insured", "insurer", "extra"),
    [
        ("test cases 2/9", dict(bill=1000, deductible=300), "370", "630", {"copay_part": "70"}),
        ("sample bill Anna", dict(bill=1200, deductible=500), "570", "630", {"deductible_remaining": "0"}),
        (
            "sample bill Lea",
            dict(bill=1200, deductible=2500),
            "1200",
            "0",
            {"deductible_remaining": "1300", "copay_part": "0"},
        ),
        ("CSS website example", dict(bill=450, deductible=300), "315", "135", {"copay_part": "15"}),
        (
            "cap reached",
            dict(bill=20000, deductible=300),
            "1000",
            "19000",
            {"copay_part": "700", "copay_cap_remaining": "0"},
        ),
        ("deductible already used (case 5)", dict(bill=200, deductible=300, deductible_used=300), "20", "180", {}),
        (
            "cap almost used",
            dict(bill=500, deductible=300, deductible_used=300, copay_used=690),
            "10",
            "490",
            {"copay_cap_remaining": "0"},
        ),
        (
            "bill below open deductible (case 4)",
            dict(bill=200, deductible=300),
            "200",
            "0",
            {"deductible_remaining": "100"},
        ),
        ("child, small bill", dict(bill=1000, deductible=0, is_child=True), "100", "900", {}),
        ("child, cap", dict(bill=10000, deductible=0, is_child=True), "350", "9650", {}),
        ("zero bill", dict(bill=0, deductible=300), "0", "0", {}),
        ("rounding", dict(bill="333.33", deductible=300), "303.33", "30.00", {"copay_part": "3.33"}),
    ],
)
def test_split(case, kwargs, insured, insurer, extra):
    result = calculate(**kwargs)
    assert result.insured_pays == D(insured), case
    assert result.insurer_pays == D(insurer), case
    assert result.insured_pays + result.insurer_pays == result.bill, case
    for name, value in extra.items():
        assert getattr(result, name) == D(value), f"{case}: {name}"


def test_results_are_decimal_with_cents():
    result = calculate(bill=1000, deductible=300)
    for name in ("bill", "deductible_part", "copay_part", "insured_pays", "insurer_pays"):
        value = getattr(result, name)
        assert isinstance(value, Decimal)
        assert value.as_tuple().exponent == -2


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(bill=1000, deductible=400),  # 400 is not a deductible for adults
        dict(bill=1000, deductible=0),  # adults have no deductible of 0
        dict(bill=1000, deductible=1000, is_child=True),  # too high for children
        dict(bill=-1, deductible=300),
        dict(bill=1000, deductible=300, deductible_used=301),
        dict(bill=1000, deductible=300, copay_used=701),
        dict(bill=1000, deductible=0, copay_used=351, is_child=True),
        dict(bill="abc", deductible=300),
        dict(bill=float("nan"), deductible=300),
    ],
)
def test_invalid_inputs(kwargs):
    with pytest.raises(ValueError):
        calculate(**kwargs)


def test_steps_read_like_the_css_example():
    steps = " | ".join(calculate(bill=450, deductible=300).steps)
    for text in ("Rechnung CHF 450.00", "Franchise CHF 300.00", "Restbetrag CHF 150.00", "10 % Selbstbehalt = CHF 15.00"):
        assert text in steps
    assert "CHF 315.00" in steps and "CHF 135.00" in steps


def test_steps_explain_the_cap():
    steps = " | ".join(calculate(bill=20000, deductible=300).steps)
    assert "Jahresmaximum von CHF 700.00" in steps
    assert "CHF 19'000.00" in steps


def test_steps_explain_bill_inside_deductible():
    steps = " | ".join(calculate(bill=1200, deductible=2500).steps)
    assert "ganz in der Franchise" in steps
    assert "Franchise CHF 1'300.00" in steps


def test_tool_definition_matches_function():
    function = CALCULATOR_TOOL["function"]
    assert function["name"] == "calculate_cost_sharing"
    params = function["parameters"]
    assert set(params["required"]) == {"bill", "deductible"}
    assert set(params["properties"]) == {"bill", "deductible", "deductible_used", "copay_used", "is_child",
                                           "hospital_days", "hospital_exempt"}


def test_run_tool_returns_amounts_and_errors_as_text():
    ok = run_tool({"bill": 1000, "deductible": 300})
    assert ok["insured_pays"] == "370.00" and ok["insurer_pays"] == "630.00"
    error = run_tool({"bill": 1000, "deductible": 400})
    assert "error" in error and "400" in error["error"]
    missing = run_tool({"bill": 1000})
    assert "error" in missing


# --- CSS-87: hospital contribution (KVV Art. 104) -------------------------------------------------
def test_hospital_contribution_is_added_on_top():
    r = calculate(bill=8000, deductible=300, hospital_days=4)
    assert r.hospital_contribution == Decimal("60.00") and r.copay_part == Decimal("700.00")
    assert r.insured_pays == Decimal("1060.00") and r.insurer_pays == Decimal("6940.00")
    assert r.as_dict()["hospital_day_fee"] == "15.00"
    assert any("Spitalbeitrag 4 Tage" in s for s in r.steps)


def test_hospital_contribution_does_not_count_towards_franchise_or_cap():
    r = calculate(bill=1000, deductible=300, copay_used=700, hospital_days=10)
    assert r.copay_part == 0 and r.hospital_contribution == Decimal("150.00")
    assert r.deductible_remaining == 0 and r.copay_cap_remaining == 0


def test_no_hospital_contribution_for_children_and_young_adults_in_education():
    child = calculate(bill=2000, deductible=0, is_child=True, hospital_days=3)
    assert child.hospital_contribution == 0 and child.hospital_exempt == "kind"
    student = calculate(bill=2000, deductible=300, hospital_days=3, hospital_exempt="ausbildung")
    assert student.hospital_contribution == 0 and student.insured_pays == Decimal("470.00")
    assert any("Ausbildung" in s for s in student.steps)


def test_hospital_contribution_never_exceeds_the_rest_of_the_bill():
    r = calculate(bill=320, deductible=300, hospital_days=5)
    assert r.hospital_contribution == Decimal("18.00") and r.insurer_pays == 0


def test_without_hospital_days_the_result_is_unchanged():
    assert "hospital_days" not in calculate(bill=800, deductible=300).as_dict()


@pytest.mark.parametrize("days", [-1, 1.5, 400, True])
def test_invalid_hospital_days(days):
    with pytest.raises(ValueError):
        calculate(bill=800, deductible=300, hospital_days=days)


# --- CSS-108: impossible numbers name their kind ---------------------------------------------------
@pytest.mark.parametrize(
    ("kwargs", "kind", "value", "limit"),
    [
        (dict(deductible=350), "invalid_franchise", "350", None),
        (dict(deductible=1000, is_child=True), "invalid_franchise", "1000", None),
        (dict(deductible=300, deductible_used=500), "deductible_over_franchise", "500", "300"),
        (dict(copay_used=900), "copay_over_cap", "900", "700"),
        (dict(copay_used=400, is_child=True), "copay_over_cap", "400", "350"),
        (dict(bill=200, own_share=300), "share_over_bill", "300", "200"),
        (dict(bill=-200, deductible=300), "negative_amount", "-200", None),
        (dict(deductible=-300), "negative_amount", "-300", None),
    ],
)
def test_impossible_input_names_the_kind(kwargs, kind, value, limit):
    found = impossible_input(**kwargs)
    assert found and found.kind == kind and found.value == Decimal(value)
    assert found.limit == (None if limit is None else Decimal(limit))


@pytest.mark.parametrize("kwargs", [
    dict(deductible=300, deductible_used=300, copay_used=700),
    dict(deductible=0, copay_used=350, is_child=True),
    dict(bill=200, own_share=200),
    dict(bill=0, deductible=2500),
])
def test_possible_inputs_pass(kwargs):
    assert impossible_input(**kwargs) is None


def test_calculate_raises_impossible_input_and_run_tool_returns_the_kind():
    with pytest.raises(ImpossibleInput) as error:
        calculate(bill=400, deductible=300, copay_used=900)
    assert error.value.impossible.kind == "copay_over_cap"
    result = run_tool({"bill": 400, "deductible": 300, "copay_used": 900})
    assert result["impossible"] == {"kind": "copay_over_cap", "value": "900", "limit": "700", "is_child": False}
    assert "error" in run_tool({"bill": "abc", "deductible": 300}) and "impossible" not in run_tool(
        {"bill": "abc", "deductible": 300})
