"""Tests for src/calculator.py. Expected values: see CSS-13 and docs/domain.md."""

from decimal import Decimal

import pytest

from src.calculator import CALCULATOR_TOOL, calculate, run_tool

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
    assert set(params["properties"]) == {"bill", "deductible", "deductible_used", "copay_used", "is_child"}


def test_run_tool_returns_amounts_and_errors_as_text():
    ok = run_tool({"bill": 1000, "deductible": 300})
    assert ok["insured_pays"] == "370.00" and ok["insurer_pays"] == "630.00"
    error = run_tool({"bill": 1000, "deductible": 400})
    assert "error" in error and "400" in error["error"]
    missing = run_tool({"bill": 1000})
    assert "error" in missing
