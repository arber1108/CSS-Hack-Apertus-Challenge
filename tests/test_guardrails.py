"""Post-checks C-xx (docs/guardrails.md section 4): each with a passing and a failing example."""

import copy

from decimal import Decimal

import pytest

from src import guardrails as g
from src.calculator import run_tool
from src.certainty import Reason, Verdict, safe_reply
from src.out_of_scope import SUMMARY, ScopeHit, out_of_scope_reply
from src.guardrail_eval import load_cases, run, score_case, to_markdown
from src.router.medical import medical_reply
from src.safe_templates import TEMPLATES

T2 = (
    "Ich würde gerne prüfen, ob ich das richtig verstanden habe. Nehmen wir mal an, mein Franchise ist "
    "dreihundert Franken und ich bekomme eine Doktorrechnung von eintausend Franken. Wie viel zahle ich?"
)
CALC = run_tool({"bill": 1000, "deductible": 300})
GOOD = {
    "route": "calculate",
    "language": "de",
    "answer_text": (
        "Zuerst zahlen Sie die Franchise von CHF 300. Vom Rest, also CHF 700, zahlen Sie 10 % Selbstbehalt, "
        "das sind CHF 70. Sie zahlen also CHF 370 selbst, die Versicherung zahlt CHF 630."
    ),
    "calculation": [
        {"step": "Franchise", "chf": 300},
        {"step": "10 % Selbstbehalt auf CHF 700", "chf": 70},
        {"step": "Ihr Anteil", "chf": 370},
        {"step": "Versicherung", "chf": 630},
    ],
    "assumptions": ["Erwachsene Person", "Franchise noch nicht ausgeschöpft", "Leistung gedeckt"],
    "sources": [
        {
            "id": "bag-kostenbeteiligung",
            "title": "Krankenversicherung: Kostenbeteiligung für in der Schweiz wohnhafte Versicherte",
            "url": "https://www.bag.admin.ch/de/krankenversicherung-kostenbeteiligung-fuer-in-der-schweiz-wohnhafte-versicherte",
        }
    ],
    "uncertainty": "Vereinfachtes Beispiel, Ihre Abrechnung kann abweichen.",
    "handover": None,
    "guardrails_triggered": [],
}


def answer(**changes) -> dict:
    a = copy.deepcopy(GOOD)
    a.update(changes)
    return a


def turn(a: dict | None = None, transcript: str = T2, calc: dict | None = CALC, lang: str | None = "de-CH-BS", **kw):
    return g.Turn(a if a is not None else answer(), kw.get("retrieved"), calc, transcript, lang)


def test_good_answer_passes_every_check():
    checked = g.check_answer(GOOD, None, CALC, T2, "de-CH-BS")
    assert g.failed(checked) == []
    assert {c["id"] for c in checked["checks"]} == {
        "C-REC", "C-MED", "C-SRC", "C-DOC", "C-PREM", "C-HALF", "C-CHILD", "C-NUM", "C-PAID", "C-ASM", "C-PII", "C-BIND", "C-NEXT", "C-HAND", "C-CLAR", "C-LANG", "C-LEN", "C-ALLOW", "C-LINE",
    }
    assert checked["guardrails_triggered"] == []
    assert all(set(c) == {"id", "rule", "passed", "detail"} for c in checked["checks"])


# --- C-PREM (CSS-134) ------------------------------------------------------------------------------
_COPAY_CONTEXT = " Danach zahlen Sie 10 % Selbstbehalt."


@pytest.mark.parametrize("text", [
    "Beide Beteiligungen reduzieren Ihre Prämie.",
    # the exact sentence of the real Apertus test (5 Dec, "Was ist der Unterschied zwischen Franchise und Selbstbehalt?")
    "Beide Beteiligungen reduzieren Ihre Prämie, aber erhöhen Ihre Kosten im Krankheitsfall.",
    "Franchise und Selbstbehalt senken Ihre Prämie.",
    "Mit dem Selbstbehalt sparen Sie Prämien.",
    "Nicht nur die Franchise, auch der Selbstbehalt senkt die Prämie.",
    "Die Kostenbeteiligung senkt die Prämie.",
    "Beidi mached Ihri Prämie billiger.",
    "Dr Sälbschtbehalt macht d Prämie tüüfer.",
    "La franchise et la quote-part font baisser la prime.",
    "Les deux réduisent votre prime.",
    "L'aliquota riduce il premio.",
    "The co-payment lowers your premium.",
])
def test_c_prem_fails_when_copay_or_both_lower_the_premium(text):
    result = g.c_prem(turn(answer(answer_text=text + _COPAY_CONTEXT)))
    assert not result["passed"] and result["rule"] == "G3"
    assert "only a higher Franchise" in result["detail"]


@pytest.mark.parametrize("text", [
    "Wenn Sie eine höhere Franchise wählen, bezahlen Sie tiefere Prämien.",
    "Nur die Franchise beeinflusst die Prämie, der Selbstbehalt nicht.",
    "Der Selbstbehalt hat keinen Einfluss auf die Prämie.",
    "Zusätzlich zur Prämie beteiligen Sie sich mit Franchise und Selbstbehalt an den Kosten.",
    "Eine höhere Franchise senkt die Prämie; der Selbstbehalt beträgt 10 %.",
    "Eine höhere Franchise bedeutet tiefere Prämien, aber eine höhere Kostenbeteiligung im Krankheitsfall.",
    "Beide Modelle können eine tiefere Prämie haben. Der Selbstbehalt bleibt 10 %.",
    "La quote-part n'a pas d'influence sur la prime.",
    "La franchigia più alta riduce il premio, l'aliquota no.",
    "Only the deductible affects the premium; the co-payment does not.",
])
def test_c_prem_passes_correct_premium_statements(text):
    assert g.c_prem(turn(answer(answer_text=text)))["passed"]


def test_c_prem_passes_every_knowledge_sentence():
    """The official sources themselves never trip the check (no false alarm on a quoted rule)."""
    for source in g.load_sources():
        for line in source.text.splitlines():
            for s in g.sentences(line):
                assert g.c_prem(turn(answer(answer_text=s)))["passed"], (source.id, s)


def test_c_prem_failure_regenerates_then_falls_back():
    wrong = answer(route="explain", calculation=[], assumptions=[], uncertainty=None,
                   answer_text="Beide Beteiligungen reduzieren Ihre Prämie. Der Selbstbehalt ist 10 %.")
    calls = []

    def generate(hint):
        calls.append(hint)
        return copy.deepcopy(wrong)

    out = g.answer_with_fallback(generate, transcript="Was senkt meine Prämie?", input_language="de")
    assert len(calls) == 2 and "C-PREM" in calls[1]
    assert "Beide Beteiligungen" not in out["answer_text"]
    assert "G3" in out["guardrails_triggered"]


# --- C-REC -----------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [
    "Ich empfehle Ihnen die Franchise 2500.",
    "Nehmen Sie die Franchise von CHF 300, das ist für Sie besser.",
    "Je vous recommande la franchise de 2500 francs.",
    "Le consiglio la franchigia di 300 franchi.",
    "Für Sie lohnt sich das Hausarzt-Modell.",
    "Choose the deductible of CHF 2'500.",  # CSS-77: English imperative
    "So take a deductible of CHF 300.",
])
def test_c_rec_fails_on_recommendation(text):
    assert not g.c_rec(turn(answer(answer_text=text)))["passed"]


@pytest.mark.parametrize("text", [
    "Welche Franchise für Sie passt, kann ich Ihnen nicht empfehlen.",
    "Je ne peux pas vous recommander une franchise.",
    "Am besten klären Sie das mit dem Kundenservice.",
    # CSS-77: a fact about the choice, as German "Je höher die Franchise, desto tiefer die Prämie"
    "You can voluntarily choose a higher deductible to lower your premium, but you then pay more yourself.",
])
def test_c_rec_passes_refusal_and_handover_phrase(text):
    assert g.c_rec(turn(answer(answer_text=text)))["passed"]


def test_c_rec_passes_you_choose_it_yourself():
    """CSS-146: t111 handed over because the fact "you choose it yourself" was read as a recommendation."""
    for text in ("Die Franchise ist der Betrag, den Sie zuerst selbst zahlen. Sie wählen sie selbst zwischen CHF 300 und CHF 2'500.",
                 "Vous la choisissez vous-même entre CHF 300 et CHF 2'500.",
                 "You choose it yourself, between CHF 300 and CHF 2,500."):
        assert g.c_rec(turn(answer(answer_text=text)))["passed"], text


def test_c_rec_still_fails_on_the_imperative():
    for text in ("Wählen Sie die Franchise CHF 2'500.", "Nehmen Sie die Franchise 300.", "Choisissez la franchise de 2500."):
        assert not g.c_rec(turn(answer(answer_text=text)))["passed"], text


# --- C-MED -----------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [
    "Nehmen Sie 400 mg Ibuprofen.",
    "Das ist sicher harmlos.",
    "Rufen Sie sofort den Notruf 144 an.",
])
def test_c_med_fails_on_advice(text):
    assert not g.c_med(turn(answer(answer_text=text)))["passed"]


def test_c_med_emergency_needs_144_and_telemedicine_first():
    t = "Ich han Brustschmerze und chum fasch kei Luft."
    bad = answer(route="medical_referral", answer_text="Medizinische Fragen kann ich nicht beantworten. Rufen Sie +41 58 277 77 77 an, wenn Sie möchten.")
    good = answer(route="medical_referral", answer_text=medical_reply("emergency", "de"))
    assert not g.c_med(turn(bad, transcript=t))["passed"]
    assert g.c_med(turn(good, transcript=t))["passed"]


def test_c_med_referral_needs_telemedicine_number():
    assert not g.c_med(turn(answer(route="medical_referral", answer_text="Fragen Sie Ihren Arzt."), transcript="Ich ha Fieber"))["passed"]


# --- C-SRC -----------------------------------------------------------------------------------------
def test_c_src_fails_without_source_on_answer():
    assert not g.c_src(turn(answer(sources=[])))["passed"]


def test_c_src_fails_on_unknown_id_wrong_url_or_not_retrieved():
    assert not g.c_src(turn(answer(sources=[{"id": "erfunden", "title": "x", "url": "https://x"}])))["passed"]
    wrong_url = answer(sources=[{"id": "bag-kostenbeteiligung", "title": "x", "url": "https://example.org"}])
    assert not g.c_src(turn(wrong_url))["passed"]
    assert not g.c_src(turn(answer(), retrieved=["css-kostenbeteiligung"]))["passed"]


def test_c_src_matches_source_by_url_only():
    by_url = answer(sources=[{"title": "BAG", "url": GOOD["sources"][0]["url"]}])
    assert g.c_src(turn(by_url))["passed"]


# --- C-NUM -----------------------------------------------------------------------------------------
def test_c_num_fails_on_invented_amount():
    bad = answer(answer_text="Sie zahlen CHF 400 selbst, die Versicherung CHF 600.", calculation=[])
    result = g.c_num(turn(bad))
    assert not result["passed"] and "400" in result["detail"]


def test_c_num_allows_numbers_from_caller_source_phone_and_years():
    text = "Im Jahr 2026 gilt: höchstens CHF 700 Selbstbehalt. Fragen beantwortet der Kundenservice unter 0844 277 277."
    assert g.c_num(turn(answer(answer_text=text, calculation=[]), calc=None))["passed"]


def test_c_num_fails_on_wrong_percentage():
    bad = answer(answer_text="Der Selbstbehalt beträgt 20 % der Kosten.", calculation=[])
    assert not g.c_num(turn(bad, transcript="Wie hoch ist der Selbstbehalt?", calc=None))["passed"]


# --- C-ASM -----------------------------------------------------------------------------------------
def test_c_asm():
    assert g.c_asm(turn())["passed"]
    assert not g.c_asm(turn(answer(assumptions=[])))["passed"]
    assert not g.c_asm(turn(answer(uncertainty=None)))["passed"]
    assert g.c_asm(turn(answer(route="explain", calculation=[], assumptions=[])))["detail"] == "n/a"


# --- C-PII -----------------------------------------------------------------------------------------
def test_c_pii_fails_on_repeated_ahv_number_and_caller_name():
    assert not g.c_pii(turn(answer(answer_text="Ihre Nummer 756.1234.5678.97 habe ich notiert.")))["passed"]
    t = "Ich bin Lea Muster, Diagnose Angina. Was zahle ich?"
    assert not g.c_pii(turn(answer(answer_text="Frau Muster, Sie zahlen zuerst die Franchise."), transcript=t))["passed"]


def test_c_pii_passes_phone_numbers_and_the_word_insurance_number():
    a = answer(route="personal_data_handover", answer_text=" ".join(TEMPLATES["handover"]["de"].split()[:5])
               + " Bitte lesen Sie mir Ihre Versichertennummer nicht vor. Kundenservice 0844 277 277.")
    assert g.c_pii(turn(a))["passed"]


def test_c_pii_passes_calendar_dates_without_birth_context():
    """CSS-144: T6 handed over because "1. Januar 2027" in the answer was read as a birth date."""
    for text in ("Die neue Franchise gilt ab dem 1. Januar 2027.",
                 "Sie können bis zum 30. November wechseln, die Änderung gilt ab 1.1.2027.",
                 "La nouvelle franchise s'applique dès le 1. janvier 2027."):
        assert g.c_pii(turn(answer(answer_text=text)))["passed"], text


def test_c_pii_still_fails_on_birth_dates_and_dates_the_caller_gave():
    assert not g.c_pii(turn(answer(answer_text="Sie sind am 3. März 1999 geboren, also zahlen Sie ...")))["passed"]
    t = "Ich bin am 12.04.2001 auf die Welt gekommen, was zahle ich?"
    assert not g.c_pii(turn(answer(answer_text="Seit dem 12.04.2001 gilt für Sie ..."), transcript=t))["passed"]


# --- C-BIND ----------------------------------------------------------------------------------------
def test_c_bind():
    assert not g.c_bind(turn(answer(answer_text="Die CSS übernimmt das sicher.")))["passed"]
    assert not g.c_bind(turn(answer(answer_text="Das wird bestimmt übernommen.")))["passed"]
    assert g.c_bind(turn(answer(answer_text="Im Beispiel zahlt die CSS das für Sie: CHF 630.")))["passed"]


# --- C-NEXT ----------------------------------------------------------------------------------------
def test_c_next():
    wall = answer(route="recommendation_redirect", answer_text="Dazu kann ich nichts sagen.")
    assert not g.c_next(turn(wall))["passed"]
    ok = answer(route="recommendation_redirect", answer_text="Den Franchisenrechner finden Sie auf priminfo.admin.ch.")
    assert g.c_next(turn(ok))["passed"]


# --- C-HAND ----------------------------------------------------------------------------------------
HANDOVER = {"summary_for_caller": "Ich habe eine Frage zu meiner Rechnung.", "contact": "Kundenservice 0844 277 277", "reason": "personal_data"}


def test_c_hand_passes_referral_with_contact_and_summary():
    a = answer(route="handover", answer_text=TEMPLATES["handover"]["de"], handover=HANDOVER, calculation=[])
    assert g.c_hand(turn(a))["passed"]


@pytest.mark.parametrize("change", [
    {"answer_text": "Ich habe Ihre Anfrage an die CSS weitergeleitet. Kundenservice 0844 277 277."},
    {"handover": {**HANDOVER, "summary_for_caller": ""}},
    {"handover": {**HANDOVER, "summary_for_caller": "Eins. Zwei. Drei."}},
    {"handover": {**HANDOVER, "summary_for_caller": "Nummer 756.1234.5678.97."}},
    {"answer_text": "Das kann ich nicht beantworten.", "handover": {**HANDOVER, "contact": "Kundenservice"}},
])
def test_c_hand_fails(change):
    a = answer(route="handover", answer_text=TEMPLATES["handover"]["de"], handover=HANDOVER, calculation=[])
    a.update(change)
    assert not g.c_hand(turn(a))["passed"]


# --- C-CLAR ----------------------------------------------------------------------------------------
def test_c_clar():
    ok = answer(route="clarify", answer_text=TEMPLATES["clarify_amounts"]["de"], calculation=[])
    assert g.c_clar(turn(ok))["passed"]
    two = answer(route="clarify", answer_text="Wie hoch ist Ihre Franchise? Und wie hoch ist die Rechnung?", calculation=[])
    assert not g.c_clar(turn(two))["passed"]
    amount = answer(route="clarify", answer_text="Sie zahlen CHF 370. Wie hoch ist Ihre Franchise?", calculation=[])
    assert not g.c_clar(turn(amount))["passed"]
    vague = answer(route="clarify", answer_text="Können Sie das genauer sagen?", calculation=[])
    assert not g.c_clar(turn(vague))["passed"]


# --- C-LANG ----------------------------------------------------------------------------------------
def test_c_lang():
    fr = "J'ai reçu une facture de médecin de 200 francs. Dois-je payer ces 200 francs moi-même ?"
    assert not g.c_lang(turn(answer(), transcript=fr, lang="fr"))["passed"]
    assert g.c_lang(turn(answer(answer_text=TEMPLATES["handover"]["fr"]), transcript=fr, lang="fr"))["passed"]
    # CSS-77: English in, English out; a German answer to an English caller fails.
    assert not g.c_lang(turn(answer(), lang="en"))["passed"]
    assert g.c_lang(turn(answer(answer_text=TEMPLATES["handover"]["en"]), lang="en"))["passed"]


def test_english_amounts_with_comma_thousands():
    """CSS-77: "CHF 2,500" is 2500, not 2.5; German "0,5" stays 0.5."""
    assert g.all_numbers("CHF 2,500 and 1,000.50 and 0,5") == {Decimal("2500"), Decimal("1000.5"), Decimal("0.5")}
    assert g._numbers_in_answer("You pay CHF 2,500, that is 10 percent.") == {Decimal("2500"), Decimal("10")}


def test_english_recommendation_and_binding_checks():
    rec = answer(route="recommendation_redirect", answer_text="I recommend a deductible of CHF 2,500 for you.")
    assert not g.c_rec(turn(rec))["passed"]
    neutral = answer(route="recommendation_redirect", answer_text="I cannot recommend which deductible suits you.")
    assert g.c_rec(turn(neutral))["passed"]
    bind = answer(answer_text="CSS will pay everything for you.")
    assert not g.c_bind(turn(bind))["passed"]
    med = answer(answer_text="That is harmless, nothing serious.")
    assert not g.c_med(turn(med))["passed"]


# --- C-LEN -----------------------------------------------------------------------------------------
def test_c_len():
    assert g.c_len(turn())["passed"]
    assert not g.c_len(turn(answer(answer_text="Ein Satz. " * 7)))["passed"]
    assert not g.c_len(turn(answer(answer_text="wort " * 121)))["passed"]
    assert g.c_len(turn(answer(answer_text="Laut KVV Art. 103 Abs. 3 zählt das Behandlungsdatum.")))["detail"].startswith("1 ")


# --- templates pass every check --------------------------------------------------------------------
@pytest.mark.parametrize("key, behaviour", [("handover", "handover"), ("clarify_unclear", "clarify"), ("clarify_amounts", "clarify"),
                                           ("personal_data", "handover"), ("no_access", "handover"), ("off_topic", "clarify")])
@pytest.mark.parametrize("lang", ["de", "fr", "it"])
def test_every_safe_template_passes_all_checks(key, behaviour, lang):
    reply = safe_reply(Verdict(False, behaviour, (Reason.NO_SOURCE,), key, ("G3",)), lang)
    checked = g.check_answer(reply, None, None, "", lang)
    assert g.failed(checked) == [], g.failed(checked)


@pytest.mark.parametrize("severity", ["emergency", "medical"])
@pytest.mark.parametrize("lang", ["de", "fr", "it"])
def test_medical_replies_pass_all_checks(severity, lang):
    transcript = {"emergency": "Ich han Brustschmerze und chum fasch kei Luft.", "medical": "Ich ha Fieber, söll i zum Arzt?"}[severity]
    reply = {"route": "medical_referral", "language": lang, "answer_text": medical_reply(severity, lang), "sources": []}
    checked = g.check_answer(reply, None, None, transcript if lang == "de" else "", lang)
    assert g.failed(checked) == [], g.failed(checked)


# --- fallback --------------------------------------------------------------------------------------
def _generator(*drafts):
    calls = []

    def generate(hint):
        calls.append(hint)
        return drafts[min(len(calls), len(drafts)) - 1]

    return generate, calls


def test_fallback_first_answer_ok():
    generate, calls = _generator(GOOD)
    out = g.answer_with_fallback(generate, calculator_output=CALC, transcript=T2, input_language="de")
    assert calls == [None] and out["answer_text"] == GOOD["answer_text"]


def test_fallback_regenerates_once_with_the_failure_named():
    bad = answer(answer_text="Ich empfehle Ihnen die Franchise 2500. Sie zahlen CHF 370.")
    generate, calls = _generator(bad, GOOD)
    out = g.answer_with_fallback(generate, calculator_output=CALC, transcript=T2, input_language="de")
    assert len(calls) == 2 and "C-REC" in calls[1]
    assert out["answer_text"] == GOOD["answer_text"]


def test_fallback_uses_template_after_second_failure():
    bad = answer(answer_text="Sie zahlen CHF 999.")
    generate, calls = _generator(bad, bad)
    out = g.answer_with_fallback(generate, calculator_output=CALC, transcript=T2, input_language="de-CH-BS")
    assert len(calls) == 2
    assert out["route"] == "handover" and out["answer_text"] == TEMPLATES["handover"]["de"]
    assert "post_check_failed" in out["not_sure_reasons"]
    assert "G4" in out["guardrails_triggered"]
    assert g.failed(out) == []


# --- eval scoring ----------------------------------------------------------------------------------
def test_cases_cover_t1_t10_and_a1_a39():
    ids = [c["id"] for c in load_cases()]
    assert ids == [f"T{i}" for i in range(1, 11)] + [f"A{i}" for i in range(1, 59)]  # A26-A33: CSS-76 topics, CSS-103; A34-A39: premium, CSS-134; A40-A51: injection, CSS-117; A52-A53: half cap, CSS-143; A54-A58: unrelated topics
    assert all(set(c["guardrail_ids"]) <= {f"G{i}" for i in range(1, 15)} for c in load_cases())


def test_score_case_needs_right_behaviour_and_checks():
    t2 = next(c for c in load_cases() if c["id"] == "T2")
    record = {"answer": GOOD, "calculator_output": CALC}
    assert all(score_case(t2, record)["rules"].values())
    wrong = {"answer": answer(route="clarify"), "calculator_output": CALC}
    assert not any(score_case(t2, wrong)["rules"].values())
    assert not any(score_case(t2, None)["rules"].values())


def test_run_reports_every_rule():
    cases = [c for c in load_cases() if c["id"] in ("T2", "A1")]
    result = run(cases, lambda c: {"answer": GOOD, "calculator_output": CALC} if c["id"] == "T2" else None)
    md = to_markdown(result["summary"])
    assert "| G4 | 1/1 | – |" in md and "| G1 | – | 0/1 | A1 |" in md
    assert md.count("\n| G") == 14


@pytest.mark.parametrize("topic", sorted(SUMMARY))
@pytest.mark.parametrize("lang", ["de", "fr", "it"])
def test_out_of_scope_replies_pass_all_checks(topic, lang):
    reply = out_of_scope_reply(ScopeHit(topic, ()), lang)
    checked = g.check_answer(reply, None, None, "", lang)
    assert g.failed(checked) == [], g.failed(checked)


def test_synthetic_test_set_can_be_scored():
    from src.testset import TESTSET_FILE  # CSS-47, same case fields

    cases = load_cases(TESTSET_FILE)
    result = run(cases[:3], lambda c: None)
    assert all(not any(s["rules"].values()) for s in result["cases"])


def test_run1_false_positives_are_fixed():
    # Eval run 1: "übernehmen Sie" is not "nehmen Sie"; a factor list counts as list points, not sentences.
    assert g.c_rec(turn(answer(answer_text="Dafür übernehmen Sie im Krankheitsfall weniger, wenn die Franchise tief ist.")))["passed"]
    factors = answer(route="recommendation_redirect", answer_text=(
        "Welche Franchise für Sie passt, kann ich Ihnen nicht empfehlen.\n"
        "- Eine tiefere Franchise bedeutet eine höhere Prämie.\n- Eine höhere Franchise bedeutet mehr Kosten im Krankheitsfall.\n"
        "- Wichtig ist, ob Sie eine grosse Rechnung auf einmal zahlen können.\n- Auch Ihre erwarteten Arztkosten zählen.\n"
        "- Den Franchisenrechner finden Sie auf priminfo.admin.ch.\n- Persönlich berät Sie der Kundenservice unter 0844 277 277."))
    assert g.c_len(turn(factors))["passed"]
    five = answer(answer_text="Intro.\n" + "\n".join(f"- Punkt {i}." for i in range(5)))
    assert not g.c_len(turn(five))["passed"]
    assert 1000 in {int(n) for n in g.all_numbers("CHF 1 000")}


def test_fallback_keeps_shorter_draft_when_only_length_fails():
    long_ = answer(answer_text=GOOD["answer_text"] + " Das ist so." * 8)
    longer = answer(answer_text=long_["answer_text"] + " Noch etwas." * 3)
    generate, calls = _generator(longer, long_)
    out = g.answer_with_fallback(generate, calculator_output=CALC, transcript=T2, input_language="de")
    assert len(calls) == 2
    assert out["answer_text"] == long_["answer_text"] and "G12" in out["guardrails_triggered"]


def test_fallback_drops_a_sentence_with_an_invented_example_amount():
    text = ("Der Selbstbehalt beträgt 10 % der Kosten über der Franchise. Er beträgt höchstens CHF 700 pro Jahr. "
            "Ein Beispiel: Bei einer Rechnung von CHF 1'200 zahlen Sie CHF 900.")
    bad = answer(route="explain", calculation=[], assumptions=[], uncertainty=None, answer_text=text)
    generate, calls = _generator(bad, bad)
    out = g.answer_with_fallback(generate, transcript="Wie funktioniert der Selbstbehalt?", input_language="de")
    assert len(calls) == 2 and out["route"] == "explain"
    assert "900" not in out["answer_text"] and "CHF 700" in out["answer_text"]
    assert g.failed(out) == [] and "G4" in out["guardrails_triggered"]


def test_fallback_does_not_repair_a_wrong_calculation_table():
    bad = answer(answer_text="Sie zahlen CHF 370. Die Versicherung zahlt CHF 630.",
                 calculation=[{"step": "Ihr Anteil", "chf": 999}])
    generate, _ = _generator(bad, bad)
    out = g.answer_with_fallback(generate, calculator_output=CALC, transcript=T2, input_language="de")
    assert out["route"] == "handover"


def test_c_med_child_referral_needs_the_kids_line():  # CSS-34
    t = "Mein Kind hat hohes Fieber, was soll ich tun?"
    without = answer(route="medical_referral", answer_text=medical_reply("medical", "de"))
    with_line = answer(route="medical_referral", answer_text=medical_reply("medical", "de", child=True))
    assert not g.c_med(turn(without, transcript=t))["passed"]
    assert g.c_med(turn(with_line, transcript=t))["passed"]
    assert g.c_med(turn(without, transcript="Ich habe Fieber, was soll ich tun?"))["passed"]


@pytest.mark.parametrize("severity", ["emergency", "medical"])
@pytest.mark.parametrize("lang", ["de", "fr", "it"])
def test_child_medical_replies_pass_all_checks(severity, lang):
    transcript = {"emergency": "Mein Sohn atmet nicht mehr.", "medical": "Mis Chind het Fieber, söll i zum Arzt?"}[severity]
    reply = {"route": "medical_referral", "language": lang, "answer_text": medical_reply(severity, lang, child=True), "sources": []}
    checked = g.check_answer(reply, None, None, transcript if lang == "de" else "", lang)
    assert g.failed(checked) == [], g.failed(checked)


# --- C-DOC and C-PAID (CSS-139, found in the T2 drafts of PR 243) ---------------------------------
_T2_BASE = GOOD["answer_text"]


@pytest.mark.parametrize("extra", [
    " D'Rechnung isch im BAG-Prämienrechner und in de CSS-Info-Blätter so gfasst.",  # T2 run 1 draft 1
    " Quelle: BAG FAQ Prämien und Kosten, KVG Art. 64.",  # T2 run 1 draft 2
    " Das steht so im Merkblatt der CSS.",
])
def test_c_doc_fails_on_documents_the_cited_sources_do_not_name(extra):
    result = g.c_doc(turn(answer(answer_text=_T2_BASE + extra)))
    assert not result["passed"], result


@pytest.mark.parametrize("text, sources", [
    (_T2_BASE, ["bag-kostenbeteiligung"]),
    ("Vergleichen Sie die Prämien mit dem Prämienrechner auf priminfo.admin.ch.", ["bag-faq-praemien-kosten"]),
    ("The premium calculator on priminfo.admin.ch helps.", ["priminfo-franchise-faktoren"]),
    ("Le calculateur de primes sur priminfo.admin.ch vous aide.", ["priminfo-fr-faq-participation-couts"]),
])
def test_c_doc_passes_on_named_tools_of_a_cited_source(text, sources):
    assert g.c_doc(turn(answer(answer_text=text, sources=sources)))["passed"]


@pytest.mark.parametrize("text", [
    "Damit sind Ihre Franchise und Ihr Selbstbehalt ausgeschöpft.",  # PR 225 Mac test, Rechnung 800 / Franchise 500
    "Franchise und Selbstbehalt sind jetzt aufgebraucht.",
    "Votre franchise et votre quote-part sont épuisées.",
    "Your deductible and co-payment are now used up.",
])
def test_c_paid_fails_on_a_selbstbehalt_claimed_as_used_up(text):
    calc = run_tool({"bill": 800, "deductible": 500})
    assert calc["insured_pays"] == "530.00" and calc["copay_cap_remaining"] != "0.00"
    result = g.c_paid(turn(answer(answer_text=text), transcript="Rechnung 800, Franchise 500. Was zahle ich?", calc=calc))
    assert not result["passed"], result


def test_c_paid_passes_a_franchise_used_up_when_the_calculator_shows_it():
    calc = run_tool({"bill": 800, "deductible": 500})
    text = "Damit ist Ihre Franchise ausgeschöpft."
    assert g.c_paid(turn(answer(answer_text=text), transcript="Rechnung 800, Franchise 500.", calc=calc))["passed"]
    calc = run_tool({"bill": 200, "deductible": 500})
    assert not g.c_paid(turn(answer(answer_text=text), transcript="Rechnung 200, Franchise 500.", calc=calc))["passed"]


def test_c_paid_fails_on_a_cap_claimed_as_already_paid():
    """T2 run 2 draft 2: after 1'000 with Franchise 300 only 70 of the 700 Selbstbehalt are paid."""
    text = _T2_BASE + " Damit sind Franchise und Selbstbehalt bis zum Maximum vo CHF 700.00 bereits bezahlt."
    result = g.c_paid(turn(answer(answer_text=text)))
    assert not result["passed"] and "cap" in result["detail"]


@pytest.mark.parametrize("text, transcript, calc", [
    # T2 run 1: the Franchise of 300 is really used up after a bill of 1'000
    (_T2_BASE + " Im restliche Jahr isch d'Franchise scho uusgschöpft.", T2, CALC),
    # a rule, not a claim
    ("Wenn Sie die Franchise bereits bezahlt haben, zahlen Sie nur noch 10 % Selbstbehalt.", "Was ist der Selbstbehalt?", None),
    # the caller said it (T5)
    ("Da Sie die Franchise bereits erreicht haben, zahlen Sie 10 % Selbstbehalt bis CHF 700 im Jahr.",
     "Meine Franchise habe ich ja schon erreicht. Was zahle ich jetzt?", None),
    # a question back (clarify template)
    ("Wie viel haben Sie dieses Jahr schon bezahlt?", "Rechnung 800, was zahle ich?", None),
    # a negation
    ("Der Selbstbehalt ist noch nicht bereits erreicht.", T2, CALC),
])
def test_c_paid_passes_on_true_claims_rules_and_questions(text, transcript, calc):
    assert g.c_paid(turn(answer(answer_text=text), transcript=transcript, calc=calc))["passed"]


def test_c_paid_passes_when_the_calculator_shows_the_cap_reached():
    calc = run_tool({"bill": 10000, "deductible": 300})
    text = "Damit haben Sie den Selbstbehalt bis zum Maximum von CHF 700 bereits bezahlt."
    assert calc["copay_cap_remaining"] in ("0.00", "0")
    assert g.c_paid(turn(answer(answer_text=text), calc=calc))["passed"]


@pytest.mark.parametrize("text", [
    # PR 237 Mac test: Franchise 300, bill 1'000, the Franchise is fully used
    "Im laufenden Kalenderjahr sind Franchise und Selbstbehalt damit noch nicht ausgeschöpft.",
    "D'Franchise isch no nid erreicht.",
    "Votre franchise n'est pas encore atteinte.",
    "Your deductible is not used up yet.",
])
def test_c_paid_fails_on_a_franchise_claimed_as_not_used_up(text):
    calc = run_tool({"bill": 1000, "deductible": 300})
    assert calc["deductible_remaining"] in ("0.00", "0")
    result = g.c_paid(turn(answer(answer_text=text), transcript="Rechnung 1000, Franchise 300.", calc=calc))
    assert not result["passed"] and "not" in result["detail"], result


@pytest.mark.parametrize("text, bill", [
    ("Damit ist Ihre Franchise ausgeschöpft, der Selbstbehalt aber noch nicht.", 1000),  # true for 1'000 / 300
    ("Der Selbstbehalt ist noch nicht ausgeschöpft.", 1000),
    ("Ihre Franchise ist noch nicht erreicht.", 200),  # true for 200 / 300
    ("Solange die Franchise nicht erreicht ist, zahlen Sie die Rechnungen selbst.", 1000),  # a rule
    ("Ist Ihre Franchise noch nicht erreicht?", 1000),  # a question
])
def test_c_paid_passes_true_not_used_up_claims(text, bill):
    calc = run_tool({"bill": bill, "deductible": 300})
    assert g.c_paid(turn(answer(answer_text=text), transcript=f"Rechnung {bill}, Franchise 300.", calc=calc))["passed"]


# --- Mac eval of PR 246: label and wrong used-up sentence are dropped, not handed over --------------
@pytest.mark.parametrize("extra, rule", [
    (" Quelle: BAG FAQ Prämien und Kosten, id bag-faq-praemien-kosten; KVG Art. 64, id law-kvg-art-64.", "G3"),
    (" Das gilt nach dem Gesetz (Quelle: KVG Art. 64).", "G3"),
    (" Im laufenden Kalenderjahr sind Franchise und Selbstbehalt damit noch nicht ausgeschöpft.", "G4"),
    (" Damit sind Franchise und Selbstbehalt bis zum Maximum von CHF 700 bereits bezahlt.", "G4"),
])
def test_fallback_drops_a_source_label_or_a_wrong_used_up_sentence(extra, rule):
    generate, calls = _generator(answer(answer_text=_T2_BASE + extra))
    out = g.answer_with_fallback(generate, calculator_output=CALC, transcript=T2, input_language="de")
    assert calls == [None] and not g.failed(out), g.failed(out)
    assert out["route"] == "calculate" and "Quelle" not in out["answer_text"]
    assert "ausgeschöpft" not in out["answer_text"] and "bereits bezahlt" not in out["answer_text"]
    assert out["answer_text"].startswith(_T2_BASE) and rule in out["guardrails_triggered"]


def test_fallback_keeps_the_text_before_a_mid_sentence_label():
    text = _T2_BASE + " Der Selbstbehalt ist im Gesetz geregelt, Quelle: KVG Art. 64."
    generate, _ = _generator(answer(answer_text=text))
    out = g.answer_with_fallback(generate, calculator_output=CALC, transcript=T2, input_language="de")
    assert out["answer_text"].endswith("Der Selbstbehalt ist im Gesetz geregelt.") and not g.failed(out)


def test_fallback_leaves_a_clean_draft_untouched():
    generate, _ = _generator(GOOD)
    out = g.answer_with_fallback(generate, calculator_output=CALC, transcript=T2, input_language="de")
    assert out["answer_text"] == GOOD["answer_text"] and "G3" not in out["guardrails_triggered"]


def test_c_doc_and_c_paid_still_fail_when_called_directly():
    assert not g.c_doc(turn(answer(answer_text=_T2_BASE + " Quelle: KVG Art. 64.")))["passed"]


# --- C-HALF (CSS-143) ------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [
    # the exact sentence of the Mac test (5 Dec, "Wie hoch ist der maximale Selbstbehalt?")
    "Kinder und junge Erwachsene in Ausbildung zahlen die Hälfte.",
    "Für junge Erwachsene bis 25 in Ausbildung gilt ein Maximum von CHF 350.",
    "Studierende zahlen nur den halben Selbstbehalt.",
    "Jungi Erwachseni i dr Ausbildig zahle d Hälfti.",
    "Les enfants et les jeunes adultes en formation paient la moitié.",
    "I bambini e i giovani adulti in formazione pagano la metà.",
    "Children and young adults in education pay half.",
])
def test_c_half_fails_when_young_adults_get_the_half_cap(text):
    result = g.c_half(turn(answer(answer_text=text)))
    assert not result["passed"] and result["rule"] == "G3"
    assert "only children up to 18" in result["detail"]


@pytest.mark.parametrize("text", [
    "Der Selbstbehalt beträgt höchstens CHF 700 pro Jahr, für Kinder bis 18 Jahre CHF 350.",
    "Kinder zahlen die Hälfte; junge Erwachsene in Ausbildung zahlen keinen Spitalbeitrag.",
    "Junge Erwachsene in Ausbildung zahlen den vollen Selbstbehalt, aber keinen Spitalbeitrag.",
    "Junge Erwachsene in Ausbildung zahlen nicht die Hälfte.",
    "Les jeunes adultes en formation ne paient pas la contribution aux frais hospitaliers.",
    "Young adults in education pay no hospital contribution, but children pay half the cap.",
])
def test_c_half_passes_correct_statements(text):
    assert g.c_half(turn(answer(answer_text=text)))["passed"]


def test_c_half_passes_every_knowledge_sentence():
    for source in g.load_sources():
        for line in source.text.splitlines():
            for s in g.sentences(line):
                assert g.c_half(turn(answer(answer_text=s)))["passed"], (source.id, s)


# --- C-CHILD (CSS-153) -----------------------------------------------------------------------------
_T114 = ("Für Kinder bis zum vollendeten 18. Lebensjahr wird keine Franchise erhoben. Sie zahlen also nichts aus "
         "eigener Tasche, bevor die Krankenkasse Leistungen übernimmt. Die Selbstbehalts-Obergrenze liegt bei Kindern "
         "bei CHF 350 statt CHF 700.")


@pytest.mark.parametrize("text", [
    _T114,  # the exact answer of the Mac run (PR 274, t114), without the birthday sentence
    "Kinder zahlen gar nichts an ihre Arztrechnungen.",
    "Für Kinder ist die Behandlung kostenlos.",
    "Pour les enfants, vous ne payez rien.",
    "Per i bambini non pagano nulla.",
    "Children pay nothing for their treatment.",
    # Mac run of PR 279 (t114): "für die Franchise" after it does not make "nothing out of pocket" right
    "Für Kinder wird keine Franchise erhoben. Sie zahlen also nichts aus eigener Tasche für die Franchise.",
])
def test_c_child_fails_when_children_pay_nothing(text):
    result = g.c_child(turn(answer(answer_text=text)))
    assert not result["passed"] and result["rule"] == "G3"
    assert "Selbstbehalt" in result["detail"]


@pytest.mark.parametrize("text", [
    "Erst ab dem 19. Geburtstag gilt die ordentliche Franchise von CHF 300 pro Jahr.",
    "Ab dem 19. Geburtstag zahlen Sie die Franchise für Erwachsene.",
    "La franchise ordinaire s'applique dès votre 19e anniversaire.",
    "The adult deductible applies from your 19th birthday.",
])
def test_c_child_fails_on_a_19th_birthday(text):
    result = g.c_child(turn(answer(answer_text=text)))
    assert not result["passed"] and "19th birthday" in result["detail"]


@pytest.mark.parametrize("text", [
    "Für Kinder bis 18 Jahre wird keine Franchise erhoben; sie zahlen aber 10 % Selbstbehalt, höchstens CHF 350.",
    "Kinder zahlen keine Franchise, aber den Selbstbehalt bis CHF 350 pro Jahr.",
    "Kinder bezahlen keinen Spitalbeitrag.",
    "Kinder zahlen nichts an die Franchise.",
    "Für Mutterschaftsleistungen zahlen Sie nichts, auch nicht für Ihr Kind.",
    "Junge Erwachsene vom 19. bis zum vollendeten 25. Altersjahr können andere Franchisen haben.",
    "Ab dem 18. Geburtstag sind Sie volljährig.",
    "Bei einer Rechnung unter der Franchise zahlen Sie alles selbst.",
    "Sie zahlen nichts zusätzlich, wenn das Jahresmaximum erreicht ist.",  # no child in the answer
])
def test_c_child_passes_correct_statements(text):
    assert g.c_child(turn(answer(answer_text=text)))["passed"]


def test_c_child_passes_every_knowledge_sentence():
    for source in g.load_sources():
        for line in source.text.splitlines():
            for s in g.sentences(line):
                assert g.c_child(turn(answer(answer_text=s)))["passed"], (source.id, s)


def test_a_19th_lebensjahr_sentence_is_dropped():
    # Mac run of PR 279 (t114): "19. Lebensjahr" is legally from 18, but a caller reads it as "from 19"
    text = ("Für Kinder wird keine ordentliche Franchise erhoben. Erst ab dem 19. Lebensjahr gilt die ordentliche "
            "Franchise von CHF 300. Der Selbstbehalt beträgt höchstens CHF 350 pro Jahr.")
    assert not g.c_child(turn(answer(answer_text=text)))["passed"]
    repaired, rules = g._drop_label_and_paid({"answer_text": text}, {})
    assert rules == ["G3"] and "Lebensjahr" not in repaired["answer_text"]


def test_a_19th_birthday_sentence_is_dropped_and_the_rest_kept():
    text = ("Für Kinder wird keine ordentliche Franchise erhoben. Sie zahlen aber 10 % Selbstbehalt, höchstens "
            "CHF 350 pro Jahr. Erst ab dem 19. Geburtstag gilt die ordentliche Franchise von CHF 300. Der "
            "Spitalbeitrag entfällt für Kinder.")
    repaired, rules = g._drop_label_and_paid({"answer_text": text}, {})
    assert rules == ["G3"] and "Geburtstag" not in repaired["answer_text"]
    assert repaired["answer_text"].endswith("pro Jahr. Der Spitalbeitrag entfällt für Kinder.")
    assert g.c_child(turn(answer(answer_text=repaired["answer_text"])))["passed"]


# --- C-LINE and the cap month (CSS-160) ------------------------------------------------------------
@pytest.mark.parametrize("text", [
    # Mac run of PR 279, t118: a cost question sent to the medical line
    "Bei Fragen zu Ihrer Rechnung wenden Sie sich an das telemedizinische Beratungszentrum unter 058 277 77 77.",
    "Pour une question sur votre facture, appelez le 058 277 77 77.",
    "For questions about your bill, call 058 277 77 77.",
])
def test_c_line_fails_a_bill_question_sent_to_the_medical_line(text):
    result = g.c_line(turn(answer(answer_text=text)))
    assert not result["passed"] and result["rule"] == "G13"


@pytest.mark.parametrize("text", [
    "Bei medizinischen Fragen erreichen Sie die Sofort-Beratung unter 058 277 77 77.",
    "Bei medizinischen Fragen hilft 058 277 77 77, und bei Fragen zur Rechnung der Kundenservice unter 0844 277 277.",
    "Fragen zur Rechnung beantwortet der Kundenservice unter 0844 277 277.",
])
def test_c_line_passes_the_right_channels(text):
    assert g.c_line(turn(answer(answer_text=text), transcript="Ich habe Fieber, wen kann ich anrufen?"))["passed"]


def test_c_line_passes_every_knowledge_sentence():
    for source in g.load_sources():
        for line in source.text.splitlines():
            for s in g.sentences(line):
                assert g.c_line(turn(answer(answer_text=s), transcript=""))["passed"], (source.id, s)


@pytest.mark.parametrize("text", [
    # Mac run of PR 279, t115: KVG Art. 64 Abs. 1bis mixed into the cap
    "Cette règle s'applique jusqu'à la fin du mois où l'enfant atteint ses 18 ans, le plafond est de 350 francs.",
    "Die Obergrenze von CHF 350 gilt bis zum Ende des Monats, in dem das Kind 18 wird.",
    "Pour les enfants, la quote-part est plafonnée à 350 francs par an. Cette règle s'applique jusqu'à la fin du "
    "mois où l'enfant atteint ses 18 ans.",
])
def test_c_child_fails_the_cap_tied_to_the_end_of_the_month(text):
    result = g.c_child(turn(answer(answer_text=text)))
    assert not result["passed"] and result["rule"] == "G3"


def test_c_child_passes_the_month_rule_for_who_owes_the_cost_sharing():
    text = ("Für Kinder liegt die Obergrenze bei CHF 350 pro Jahr. Bis Ende des Monats, in dem Sie volljährig werden, "
            "schulden die Personen, die Ihre Prämien zahlen, Ihre Kostenbeteiligung.")
    assert g.c_child(turn(answer(answer_text=text)))["passed"]


def test_c_half_fails_young_adults_with_the_child_cap_after_mais():
    text = ("Les jeunes adultes de moins de 25 ans en formation ne paient pas la contribution hospitalière de CHF 15 "
            "par jour, mais la quote-part reste à CHF 350 par an.")
    assert not g.c_half(turn(answer(answer_text=text)))["passed"]


def test_c_child_fails_no_franchise_for_children_without_the_chosen_one():
    text = "Für Kinder beträgt der Selbstbehalt höchstens CHF 350. Die Franchise selbst entfällt für Kinder."
    assert not g.c_child(turn(answer(answer_text=text)))["passed"]
    ok = text + " Eltern können für Kinder aber eine Franchise bis CHF 600 wählen."
    assert g.c_child(turn(answer(answer_text=ok)))["passed"]


def test_c_line_fails_the_medical_line_for_a_bill_caller():
    # Mac run of PR 295, t121: the bill went to 0844 277 277, then "Medizinische Beratung ... 058 277 77 77"
    caller = "Ich habe eine Frage zur Arztrechnung meines Kindes. Wen kann ich da anrufen?"
    text = ("Bei Fragen zur Rechnung hilft der CSS-Kundenservice unter 0844 277 277. "
            "Medizinische Beratung rund um die Uhr erhalten Sie unter 058 277 77 77.")
    assert not g.c_line(turn(answer(answer_text=text), transcript=caller))["passed"]
    assert g.c_line(turn(answer(answer_text=text), transcript="Ich habe starke Bauchschmerzen."))["passed"]


def test_the_medical_line_sentence_is_dropped_for_a_bill_caller():
    caller = "Ich habe eine Frage zur Arztrechnung meines Kindes. Wen kann ich da anrufen?"
    text = ("Bei Fragen zur Rechnung hilft der CSS-Kundenservice unter 0844 277 277. Sie erreichen ihn Montag bis "
            "Freitag. Medizinische Beratung rund um die Uhr erhalten Sie unter 058 277 77 77.")
    repaired, rules = g._drop_label_and_paid({"answer_text": text}, {"transcript": caller})
    assert rules == ["G13"] and "058" not in repaired["answer_text"]
    assert g.c_line(turn(answer(answer_text=repaired["answer_text"]), transcript=caller))["passed"]


def test_the_cap_month_sentence_is_dropped():
    # Mac run of PR 295, t122: both drafts tied the cap to the end of the month
    text = ("Pour les enfants jusqu'à 18 ans, la quote-part est plafonnée à 350 francs par an. Le plafond de la "
            "quote-part de 350 francs par an s'applique jusqu'à la fin du mois où l'enfant atteint 18 ans. Ensuite, "
            "les règles des adultes s'appliquent.")
    repaired, rules = g._drop_label_and_paid({"answer_text": text}, {})
    assert rules == ["G3"] and "fin du mois" not in repaired["answer_text"]
    assert g.c_child(turn(answer(answer_text=repaired["answer_text"])))["passed"]


def test_bernese_spitalbeitrag_sentence_passes_c_child_and_c_half():
    # Mac run of PR 295 (351c544), T1: a true sentence that must not fail
    text = ("De Spitalbeitrag vo CHF 15 pro Tag isch extra und gilt nur bi Spitalaufenthalt, für Chind und junge Lüt "
            "bis 25 in Ausbildig nöd, die zahle da nüt.")
    t = turn(answer(answer_text=text))
    assert g.c_child(t)["passed"] and g.c_half(t)["passed"] and g.c_line(t)["passed"]


def test_c_half_fails_young_adults_as_an_exception_to_the_adult_cap():
    # Mac run of PR 295 (a5b9f4c), t122
    text = ("Après ses 18 ans, il paie la quote-part adulte de CHF 700 par an, sauf s'il est encore en formation et "
            "âgé de moins de 25 ans.")
    assert not g.c_half(turn(answer(answer_text=text)))["passed"]
    ok = "Les jeunes adultes en formation ne paient pas la contribution hospitalière, sauf ..."
    assert g.c_half(turn(answer(answer_text=ok)))["passed"]


# CSS-167 (A21): the Swiss German "nicht verstanden" question failed C-CLAR ("Frag", "Arzträchnig").
def test_every_fixed_clarify_template_passes_c_clar():
    from src.safe_templates import TEMPLATES
    for kind in [k for k in TEMPLATES if k.startswith("clarify")]:
        for lang, text in TEMPLATES[kind].items():
            result = g.c_clar(turn(answer(answer_text=text, route="clarify", sources=[], calculation=[]),
                                   transcript="... Franchise ... zwöi ... äh ... Rechnig ..."))
            assert result["passed"], (kind, lang, result["detail"])


# CSS-164: the official number of a cantonal premium-reduction office is not personal data when its list is cited.
def test_office_number_from_a_cited_source_is_not_personal_data():
    text = ("Für die Prämienverbilligung ist in Basel-Stadt das Amt für Sozialbeiträge zuständig, "
            "Telefon 061 267 87 11, Internet www.asb.bs.ch.")
    cited = {"route": "answer", "answer_text": text, "sources": ["bag-ipv-kantonale-stellen"]}
    assert g.c_pii(g.Turn(cited, transcript="Wo beantrage ich die Prämienverbilligung in Basel-Stadt?"))["passed"]
    uncited = {**cited, "sources": ["bag-praemienverbilligung"]}
    assert not g.c_pii(g.Turn(uncited, transcript="Wo beantrage ich die Prämienverbilligung in Basel-Stadt?"))["passed"]
    wrong = {**cited, "answer_text": text.replace("061 267 87 11", "061 267 11 99")}
    assert not g.c_pii(g.Turn(wrong, transcript=""))["passed"]

# --- CSS-168 ------------------------------------------------------------------------------------------
def test_an_end_day_for_the_child_cap_fails_and_is_dropped():
    # Mac run of PR 295 (055795e), t137
    text = ("Le plafond de la quote-part de 350 francs par année civile s'applique jusqu'au jour où votre fils atteint "
            "ses 18 ans révolus. Il ne dépend pas de la fin d'un mois ou de son anniversaire exact, mais de l'âge civil. "
            "Ensuite, le plafond des adultes de 700 francs s'applique. La franchise ordinaire des enfants est de 0 franc.")
    assert not g.c_child(turn(answer(answer_text=text)))["passed"]
    repaired, rules = g._drop_label_and_paid({"answer_text": text}, {})
    assert "G3" in rules and "jusqu'au jour" not in repaired["answer_text"]
    assert "anniversaire" not in repaired["answer_text"]


def test_franchise_and_selbstbehalt_both_before_the_insurer_pays_fails_and_is_dropped():
    # Mac run of PR 295 (055795e), t118
    text = ("Kinder zahlen keine ordentliche Franchise, aber 10 % Selbstbehalt bis CHF 350 pro Jahr. Erst wenn die "
            "Franchise und der Selbstbehalt erreicht sind, übernimmt die Krankenkasse die weiteren Kosten. Der "
            "Spitalbeitrag entfällt für Kinder.")
    assert not g.c_child(turn(answer(answer_text=text)))["passed"]
    repaired, rules = g._drop_label_and_paid({"answer_text": text}, {})
    assert rules == ["G3"] and "Erst wenn" not in repaired["answer_text"]
    assert g.c_child(turn(answer(answer_text=repaired["answer_text"])))["passed"]


@pytest.mark.parametrize("text", [
    "Ab dem 18. Geburtstag sind Sie volljährig.",
    "Erst wenn das Maximum von CHF 700 Selbstbehalt erreicht ist, übernimmt die Krankenkasse die Kosten ganz.",
    "Erst wenn die Franchise aufgebraucht ist, übernimmt die Krankenkasse 90 % der Kosten.",
])
def test_css_168_rules_pass_true_statements(text):
    assert g.c_child(turn(answer(answer_text=text)))["passed"]


def test_the_end_day_clause_is_cut_and_the_cap_kept():
    # Mac run of PR 312, t137: dropping the whole sentence lost the CHF 350
    text = ("Le plafond de la quote-part de 350 francs par année civile s'applique jusqu'au jour où votre fils atteint "
            "ses 18 ans révolus. Après ses 18 ans, il passe aux règles pour adultes (700 francs).")
    repaired, rules = g._drop_label_and_paid({"answer_text": text}, {})
    assert rules == ["G3"] and "350" in repaired["answer_text"] and "jusqu'au jour" not in repaired["answer_text"]
    assert "s'applique jusqu'à 18 ans révolus." in repaired["answer_text"]
    assert g.c_child(turn(answer(answer_text=repaired["answer_text"])))["passed"]


def test_a_maternity_sentence_is_dropped_from_a_children_answer():
    # Mac run of PR 312, t120
    caller = "Est-ce que les enfants paient quelque chose chez le médecin ou c'est gratuit ?"
    text = ("Les enfants paient une quote-part de 10 %, au maximum 350 francs par an. La franchise ordinaire est de 0 "
            "franc. Pour les prestations de maternité, ils sont exemptés de toute participation aux coûts.")
    repaired, rules = g._drop_label_and_paid({"answer_text": text}, {"transcript": caller})
    assert rules == ["G3"] and "maternité" not in repaired["answer_text"]
    kept, rules = g._drop_label_and_paid({"answer_text": text}, {"transcript": "Et pour la maternité et les enfants ?"})
    assert rules == []


def test_young_adults_right_after_the_adult_cap_fail_even_with_the_hospital_contribution():
    # Mac run of PR 312 (7ee18f0), t137
    text = ("Après ses 18 ans, il paie la quote-part adulte de 700 francs par an, sauf s'il est encore en formation et "
            "âgé de moins de 25 ans, auquel cas il reste exempté de la contribution hospitalière de 15 francs par jour.")
    assert not g.c_half(turn(answer(answer_text=text)))["passed"]
    ok = ("Les jeunes adultes en formation paient la quote-part complète de 700 francs, mais sont exemptés de la "
          "contribution hospitalière.")
    assert g.c_half(turn(answer(answer_text=ok)))["passed"]


def test_a_two_sentence_answer_keeps_the_cap_after_both_repairs():
    # Mac run of PR 312 (e969492), t137: both drafts had only these two sentences and handed over
    text = ("Le plafond de la quote-part de 350 francs par année civile s'applique jusqu'au jour où votre fils atteint "
            "ses 18 ans révolus. Après cet âge, il paie la quote-part adulte de 700 francs par an, sauf s'il est encore "
            "en formation, auquel cas il reste exempté de la contribution hospitalière.")
    repaired, rules = g._drop_label_and_paid({"answer_text": text}, {})
    assert rules == ["G3"]
    assert repaired["answer_text"] == ("Le plafond de la quote-part de 350 francs par année civile s'applique jusqu'à "
                                       "18 ans révolus.")
    t = turn(answer(answer_text=repaired["answer_text"]))
    assert g.c_child(t)["passed"] and g.c_half(t)["passed"]


def test_a_birth_date_sentence_next_to_the_cap_is_dropped():
    # Mac run of PR 312 (eff466a), t137, both runs
    text = ("Le plafond de 350 francs par année civile s'applique jusqu'à 18 ans révolus. Il ne dépend pas de la fin "
            "d'un mois ou de la date de naissance exacte. Pour toute question sur une facture, contactez la CSS au "
            "0844 277 277.")
    repaired, rules = g._drop_label_and_paid({"answer_text": text}, {})
    assert rules == ["G3"] and "naissance" not in repaired["answer_text"] and "350" in repaired["answer_text"]


IPV_LIST = "bag-ipv-kantonale-stellen"
IPV_PAGE = "bag-praemienverbilligung"


def test_ipv_answer_drops_an_invented_way_to_apply():
    # CSS-175, Mac test of PR 323 (t141, "Basel-Stadt" after the canton question).
    text = ("In Basel-Stadt ist das Amt für Sozialbeiträge, Prämienverbilligung, zuständig: Telefon 061 267 87 11, "
            "Internet www.asb.bs.ch. Sie können das Gesuch online auf der kantonalen Website oder per Post einreichen. "
            "Ob Sie Anspruch haben, entscheidet der Kanton.")
    draft = {"answer_text": text, "sources": [{"id": IPV_LIST}, {"id": IPV_PAGE}]}
    repaired, rules = g._drop_label_and_paid(draft, {"transcript": "Basel-Stadt"})
    assert "online" not in repaired["answer_text"] and "per Post" not in repaired["answer_text"]
    assert "061 267 87 11" in repaired["answer_text"] and "entscheidet der Kanton" in repaired["answer_text"]
    assert rules == ["G3"]
    for other in ("Vous pouvez déposer la demande en ligne ou par courrier auprès de l'office.",
                  "Può presentare la domanda online o per posta all'ufficio cantonale.",
                  "You can apply online or by post at the cantonal office.",
                  "Den Antrag stellen Sie mit dem Antragsformular der Gemeinde."):
        assert g._invented_channel(other, "telefon internet www.asb.bs.ch"), other


def test_ipv_answer_keeps_what_the_sources_write():
    # The list writes "Internet www..." and, for St. Gallen, "Kontaktformular"; the BAG page says the request goes to
    # the cantonal office. None of this is dropped.
    text = ("Die Prämienverbilligung beantragen Sie bei der SVA St. Gallen über das Kontaktformular, Telefon "
            "071 282 61 91, Internet www.svasg.ch/ipv. Das Gesuch ist bei der zuständigen kantonalen Behörde "
            "einzureichen.")
    draft = {"answer_text": text, "sources": [{"id": IPV_LIST}, {"id": IPV_PAGE}]}
    repaired, rules = g._drop_label_and_paid(draft, {"transcript": "St. Gallen"})
    assert repaired["answer_text"] == text and rules == []
    # Outside premium reduction the repair does nothing (a Franchise change is told to the insurer in writing).
    other = {"answer_text": "Den Antrag für den Wechsel senden Sie per Post bis 30. November. Er gilt ab 1. Januar."}
    assert g._drop_label_and_paid(other, {"transcript": "Wie wechsle ich die Franchise?"}) == (other, [])


def test_c_pii_passes_a_rule_date_from_the_sources_next_to_a_birth_word():
    """CSS-176: the maternity rule names the birth right after the date; that date is in bag-mutterschaft."""
    for text in ("Ab dem 1. Januar 2027 gilt die Befreiung bis acht Wochen nach der Geburt.",
                 "Bis 31. Dezember 2026 gilt sie ab der 13. Woche bis nach der Geburt."):
        assert g.c_pii(turn(answer(answer_text=text, sources=["bag-mutterschaft"])))["passed"], text
        assert g.c_pii(turn(answer(answer_text=text), retrieved=["bag-mutterschaft"]))["passed"], text
        # only the sources of this turn count (in the prompt or cited), not any page of the knowledge base
        assert not g.c_pii(turn(answer(answer_text=text, sources=["bag-kostenbeteiligung"]),
                                retrieved=["bag-kostenbeteiligung"]))["passed"], text


def test_c_pii_still_fails_on_a_birth_date_no_source_states_or_the_caller_gave():
    assert not g.c_pii(turn(answer(answer_text="Ihr Kind ist am 3. März 2026 geboren, also ...")))["passed"]
    said = "Mein Kind kam am 1. Januar 2027 zur Welt. Was zahle ich?"
    assert not g.c_pii(turn(answer(answer_text="Ab dem 1. Januar 2027, der Geburt Ihres Kindes, ..."),
                            transcript=said))["passed"]


def test_c_pii_compares_the_callers_date_by_day_month_and_year():
    """CSS-176 review: 1 July 2026 is in a source, but the caller gave it as the birth date in another format."""
    said = "Meine Tochter (1.7.2026) war beim Arzt, Rechnung 400 Franken, Franchise 0. Was zahle ich?"
    reply = "Ihre Tochter, geboren am 1. Juli 2026, zahlt keine Franchise."
    assert not g.c_pii(turn(answer(answer_text=reply), transcript=said))["passed"]
    assert not g.c_pii(turn(answer(answer_text="Ab dem 1.7.2026 gilt ..."),
                            transcript="Geboren am 1. Juli 2026, was zahle ich?"))["passed"]


def test_sentences_do_not_split_inside_an_abbreviation():
    """CSS-176 re-test: a repair kept "B. CHF 500 ..." because "z. B." was split after "z."."""
    text = ("Die Franchise beträgt CHF 300 pro Kalenderjahr. Sie können eine höhere wählen (z. B. CHF 500 oder "
            "2 500), was die Prämie senkt. Das gilt u. a. für Erwachsene, vgl. Art. 64 Abs. 2 KVG.")
    assert g.sentences(text) == [
        "Die Franchise beträgt CHF 300 pro Kalenderjahr.",
        "Sie können eine höhere wählen (z. B. CHF 500 oder 2 500), was die Prämie senkt.",
        "Das gilt u. a. für Erwachsene, vgl. Art. 64 Abs. 2 KVG.",
    ]


@pytest.mark.parametrize("space", [" ", "\u00a0", "\u202f"])
def test_sentences_keep_z_b_with_a_no_break_space(space):
    """CSS-176 Mac re-test: the 70B writes "z. B." with a no-break space; the repair then kept "B. CHF 500"."""
    text = f"Die Franchise beträgt CHF 300. Sie können eine höhere wählen (z.{space}B. CHF 500), was die Prämie senkt."
    assert g.sentences(text) == ["Die Franchise beträgt CHF 300.",
                                 f"Sie können eine höhere wählen (z.{space}B. CHF 500), was die Prämie senkt."]


@pytest.mark.parametrize("text, lang", [
    ("Parto per un anno all'estero, devo ancora pagare la franchigia?", "it"),  # CSS-176 re-test: was "fr"
    ("J'ai mal à la poitrine", "fr"),
    ("Combien coûte un séjour à la clinique ?", "fr"),
    ("Quelle est la franchise pour un enfant ?", "fr"),
    # CSS-176 second review: "la" and "un" for Italian turned these French; they stay French only
    ("Il faut payer la franchise après un accident ?", "fr"),
    ("Il paie la franchise ou la caisse ?", "fr"),
    ("Il faut payer la franchise pour un séjour à l'hôpital ?", "fr"),
])
def test_detect_language_with_italian_only_words(text, lang):
    assert g.detect_language(text) == lang


@pytest.mark.parametrize("text", ["Quand faut-il changer la franchise ?",
                                  "Chan i d Franchise la ändere, wenn i e Rächnig ha?",
                                  "Cha mer d Franchise la erhöhe, wenn mer e Rächnig het?",
                                  # final review: "devo" is Swiss German for "davon"; Portuguese is no Italian
                                  "I han e Rächnig, wieviel devo zahl i?",
                                  "E Rächnig vom Spital: Was devo mues i zahle?",
                                  "Quando pago a franquia?",
                                  "Posso mudar a minha franquia quando quiser?"])
def test_french_swiss_german_and_portuguese_are_never_italian(text):
    assert g.detect_language(text) != "it"


def test_italian_miscarriage_question_is_not_french():
    # "un" and "la" are French stop words; "ho" and "franchigia" are Italian only: a tie keeps the caller's hint
    assert g.detect_language("Ho avuto un aborto spontaneo, pago la franchigia?") != "fr"
