"""CSS-141 (Mac test of PR 230): the answer text calls the bill a Franchise; French answers say "Selbstbehalt"."""

import pytest

from src.answer import respond


def router(label: str):
    from types import SimpleNamespace
    return lambda text, history=None: SimpleNamespace(label=label, abstain=False, confidence=0.9)


def llm(calc: dict, answer: dict):
    return lambda messages, schema, fast: calc if fast else answer


# CSS-141 (Mac test of PR 230): the calculator steps are German, so French answers said "Selbstbehalt".
@pytest.mark.parametrize("language, text, expected", [
    ("fr", "Vous payez la franchise de CHF 300 et le Selbstbehalt de CHF 50.",
     "Vous payez la franchise de CHF 300 et la quote-part de CHF 50."),
    ("fr", "Le Selbstbehalt (quote-part) est de 10 %.", "La quote-part est de 10 %."),
    ("fr", "Montant du Selbstbehalt : CHF 50", "Montant de la quote-part : CHF 50"),
    ("it", "Paga la franchigia e il Selbstbehalt di CHF 50.", "Paga la franchigia e l'aliquota di CHF 50."),
    ("it", "Selbstbehalt: CHF 50", "Aliquota: CHF 50"),
    ("de", "Sie zahlen CHF 50 Selbstbehalt.", "Sie zahlen CHF 50 Selbstbehalt."),
    ("en", "The Selbstbehalt (co-payment) is 10 %.", "The Selbstbehalt (co-payment) is 10 %."),
])
def test_copay_word_in_the_answer_language(language, text, expected):
    from src.answer import local_terms
    assert local_terms(text, language) == expected


def test_french_calculation_answer_has_no_german_copay_word():
    fake = llm({"needs_calculation": True, "bill": 800, "deductible": 300}, {"answer_text": "Vous payez CHF 300 de franchise et CHF 50 de Selbstbehalt, donc CHF 350. "
                                          "L'assurance paie CHF 450.", "sources": ["bag-kostenbeteiligung"],
                           "not_covered": False})
    answer = respond("Facture de 800 francs, franchise 300, combien je paie ?", "fr", llm=fake,
                     router=router("answer"))["answer"]
    assert "Selbstbehalt" not in answer["answer_text"] and "quote-part" in answer["answer_text"]


# CSS-141 (Mac test of PR 230): "Und wenn es 2'000 sind?" was calculated as a bill, the text called it a Franchise.
def test_c_num_fails_when_the_bill_is_called_a_franchise():
    from src.calculator import run_tool
    from src.guardrails import check_answer
    calc = run_tool({"bill": 2000, "deductible": 300})
    wrong = {"answer_text": "Wenn Sie eine Franchise von CHF 2'000 wählen, zahlen Sie CHF 470.", "sources": [],
             "calculation": []}
    right = {"answer_text": "Bei einer Rechnung von CHF 2'000 und einer Franchise von CHF 300 zahlen Sie CHF 470.",
             "sources": [], "calculation": []}
    check = lambda a: next(c for c in check_answer(a, calculator_output=calc, transcript="Und wenn es 2'000 sind?")["checks"]
                           if c["id"] == "C-NUM")
    assert not check(wrong)["passed"] and "Franchise" in check(wrong)["detail"]
    assert check(right)["passed"]


def test_c_num_allows_a_bill_below_the_franchise():
    from src.calculator import run_tool
    from src.guardrails import check_answer
    calc = run_tool({"bill": 200, "deductible": 300})  # the whole bill counts towards the Franchise
    answer = {"answer_text": "Die ganze Rechnung von CHF 200 geht an die Franchise: Franchise CHF 200 angerechnet.",
              "sources": [], "calculation": []}
    checks = check_answer(answer, calculator_output=calc, transcript="Rechnung 200, Franchise 300")["checks"]
    assert next(c for c in checks if c["id"] == "C-NUM")["passed"]


def test_g4_repair_drops_the_sentence_that_calls_the_bill_a_franchise():
    from src.calculator import run_tool
    from src.guardrails import answer_with_fallback, failed
    calc = run_tool({"bill": 2000, "deductible": 300})
    draft = {"answer_text": "Bei einer Rechnung von CHF 2'000 zahlen Sie CHF 300 Franchise und CHF 170 Selbstbehalt. "
                            "Wenn Sie eine Franchise von CHF 2'000 wählen, sieht es anders aus. "
                            "Die Versicherung zahlt CHF 1'530.",
             "sources": ["bag-kostenbeteiligung"], "route": "calculate", "language": "de",
             "assumptions": ["Vereinfachtes Beispiel."], "uncertainty": "Ihre Abrechnung kann abweichen."}
    result = answer_with_fallback(lambda hint: dict(draft), calculator_output=calc,
                                  transcript="Und wenn es 2'000 sind?", input_language="de")
    assert "Franchise von CHF 2'000" not in result["answer_text"] and "CHF 1'530" in result["answer_text"]
    assert not failed(result)
