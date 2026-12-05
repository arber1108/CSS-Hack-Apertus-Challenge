"""CSS-163: case facts for the handover summary card (G9, G6). No model, no network."""

from decimal import Decimal

from src.answer import respond
from src.api.main import turn_log
from src.guardrails import Turn, c_pii, failed
from src.handover_summary import case_facts
from src.profile import Profile
from src.sources import cite
from tests.test_answer import llm, router
from tests.test_emotion import llm as explain_llm
from tests.test_emotion import router as explain_router

HANDOVER = {"route": "handover", "answer_text": "Bitte wenden Sie sich an den Kundenservice.",
            "sources": cite(["css-kontakt-medizinischer-rat"]),
            "handover": {"summary_for_caller": "Ich habe eine Frage.", "contact": "Kundenservice 0844 277 277",
                         "reason": "own_bill"}}
QUESTION = "Kann ich meine Rechnung einreichen?"


def test_facts_with_a_calculation():
    """Lea (sample bill 2): Franchise 2500 in the bar, bill 1200 said earlier -> split 1200 / 0 by the calculator."""
    history = [{"role": "user", "content": "Ich habe eine Rechnung über 1200 Franken."},
               {"role": "assistant", "content": "Sie bezahlen alles selbst."}]
    facts = case_facts(HANDOVER, text=QUESTION, history=history, profile=Profile(deductible=2500))
    assert facts == ["Thema: Eigene Rechnung oder Leistungsentscheid", "Franchise: CHF 2'500, erwachsen",
                     "Rechnung: CHF 1'200", "Aufteilung: selbst CHF 1'200, Versicherung CHF 0"]


def test_facts_take_the_calculator_output_of_the_turn():
    calc = {"bill": "1000.00", "insured_pays": "370.00", "insurer_pays": "630.00"}
    facts = case_facts(HANDOVER, text="Franchise 300, Rechnung 1000", calc=calc,
                       profile=Profile(deductible=300, is_child=False))
    assert "Aufteilung: selbst CHF 370, Versicherung CHF 630" in facts
    assert "Rechnung: CHF 1'000" in facts


def test_facts_with_the_franchise_only():
    facts = case_facts(HANDOVER, text=QUESTION, profile=Profile(deductible=300, paid=Decimal(120), is_child=True))
    assert facts == ["Thema: Eigene Rechnung oder Leistungsentscheid", "Franchise: CHF 300, Kind",
                     "Dieses Jahr schon bezahlt: CHF 120"]


def test_facts_when_nothing_is_known():
    assert case_facts(HANDOVER, text=QUESTION) == ["Thema: Eigene Rechnung oder Leistungsentscheid"]
    assert case_facts({**HANDOVER, "handover": None}, text=QUESTION) == []


def test_out_of_scope_names_the_question_type_and_main_source():
    answer = {**HANDOVER, "sources": cite(["css-kontakt-medizinischer-rat", "priminfo"]),
              "handover": {**HANDOVER["handover"], "reason": "out_of_scope", "topic": "premium"}}
    facts = case_facts(answer, text="Wie bekomme ich eine Prämienverbilligung?")
    assert facts[0] == "Thema: Fragt nach der Prämie oder der Prämienverbilligung"


def test_names_insurance_numbers_and_dates_never_reach_the_facts():
    text = "Ich bin Lea Muster, Versichertennummer 756.1234.5678.97, Behandlung am 3.11.2026, Rechnung 1200, Franchise 2500"
    facts = case_facts(HANDOVER, text=text)
    joined = " ".join(facts)
    for leak in ("Lea", "Muster", "756", "3.11", "2026"):
        assert leak not in joined
    assert "Rechnung: CHF 1'200" in facts
    # A personal-data handover does not read the turn for amounts at all (G6: no bill details).
    pd = {**HANDOVER, "handover": {**HANDOVER["handover"], "reason": "personal_data"}}
    assert case_facts(pd, text=text) == ["Thema: Persönliche Angaben, die nur der Kundenservice prüfen kann"]


def test_a_date_of_treatment_is_never_read_as_the_bill():
    """"Rechnung vom 3.11.2026 über 1200": the bill is 1200, and no part of the date reaches the card."""
    for said in ("Ich habe eine Rechnung vom 3.11.2026 über 1200 Franken.", "Rechnung vom 12. März 2026 über 1200 Franken",
                 "Facture du 3 novembre 2026 de 1200 francs", "Fattura del 3.11. di 1200 franchi",
                 "Bill from November 3, 2026 of 1200 francs"):
        facts = case_facts(HANDOVER, text=QUESTION, history=[{"role": "user", "content": said}],
                           profile=Profile(deductible=2500))
        assert facts == ["Thema: Eigene Rechnung oder Leistungsentscheid", "Franchise: CHF 2'500, erwachsen",
                         "Rechnung: CHF 1'200", "Aufteilung: selbst CHF 1'200, Versicherung CHF 0"], said


def test_c_pii_checks_the_facts():
    answer = {**HANDOVER, "handover": {**HANDOVER["handover"], "facts": ["Name: Lea Muster"]}}
    assert not c_pii(Turn(answer=answer, transcript="Ich bin Lea Muster."))["passed"]
    answer = {**HANDOVER, "handover": {**HANDOVER["handover"], "facts": ["Versichertennummer 756.1234.5678.97"]}}
    assert not c_pii(Turn(answer=answer, transcript="x"))["passed"]


def test_pipeline_handover_carries_the_facts_and_logs_nothing_new():
    profile = Profile(deductible=2500)
    history = [{"role": "user", "content": "Rechnung 1200 Franken"}, {"role": "assistant", "content": "Gut."}]
    record = respond("Warum hat die CSS meine Rechnung nicht bezahlt?", "de", history, profile=profile,
                     llm=llm(), router=router("answer"))
    answer = record["answer"]
    assert answer["route"] == "handover" and failed(answer) == [], failed(answer)
    assert answer["handover"]["summary_for_caller"]  # the generic sentence stays (C-HAND: at most 2 sentences)
    assert "Franchise: CHF 2'500, erwachsen" in answer["handover"]["facts"]
    assert "Aufteilung: selbst CHF 1'200, Versicherung CHF 0" in answer["handover"]["facts"]
    log = str(turn_log(record, 5))
    assert "facts" not in log and not any(n in log for n in ("2500", "2'500", "1200", "1'200"))


def test_g15_contact_offer_on_a_generated_answer_carries_the_facts():
    """The other exit of respond(): a generated answer with the G15 contact offer gets the facts too."""
    answer = respond("Ich habe Angst, ich habe kein Geld. Was ist die Franchise?", "de", profile=Profile(deductible=2500),
                     llm=explain_llm(), router=explain_router("answer"))["answer"]
    assert answer["route"] == "explain" and answer["handover"]["reason"] == "upset" and failed(answer) == []
    assert answer["handover"]["facts"][0] == "Thema: Die Erklärung des Assistenten hat nicht gereicht"
    assert "Franchise: CHF 2'500, erwachsen" in answer["handover"]["facts"]


def test_bill_submission_topic():
    """CSS-174: "Kann ich meine Rechnung einreichen?" (out of scope, own_bill) -> topic "submit a bill", not "status"."""
    from src.out_of_scope import check_out_of_scope, out_of_scope_reply

    reply = out_of_scope_reply(check_out_of_scope(QUESTION), "de")
    facts = case_facts(reply, text=QUESTION)
    assert facts[0] == "Thema: Möchte eine Rechnung einreichen"
    status = out_of_scope_reply(check_out_of_scope("Wann bekomme ich meine Rückerstattung?"), "de")
    assert case_facts(status, text="Wann bekomme ich meine Rückerstattung?")[0] == (
        "Thema: Fragt nach dem Stand einer eigenen Rechnung oder Rückerstattung")
