"""Output allowlist C-ALLOW (CSS-119): only known routes, contacts, links and sources may leave the server.

Every fixed reply must pass, and each kind of bad output must be blocked; in the answer loop a blocked
draft is regenerated once and then replaced by the fixed template.
"""

import copy

import pytest

from src import guardrails as g
from src.allowlist import ALLOWED_ROUTES, allowed_hosts, contact_phones, host_allowed, normalise_phone, violations
from src.certainty import Reason, Signals, assess, safe_reply
from src.out_of_scope import SUMMARY, ScopeHit, out_of_scope_reply
from src.router.medical import medical_reply
from src.safe_templates import IMPOSSIBLE, TEMPLATES, impossible_reply

from tests.test_guardrails import CALC, GOOD, T2

CONTACT = {"de": "css-kontakt-medizinischer-rat", "gsw": "css-kontakt-medizinischer-rat", "fr": "css-fr-contact",
           "it": "css-it-contatto", "en": "css-kontakt-medizinischer-rat"}


def _answer(text: str, route: str = "handover", sources=("css-kontakt-medizinischer-rat",), **extra) -> dict:
    return {"route": route, "answer_text": text, "sources": list(sources), "calculation": [], "assumptions": [],
            "uncertainty": None, "handover": None, **extra}


def _allow(answer: dict) -> dict:
    return g.c_allow(g.Turn(answer, None, None, "", "de"))


# --- the allowlist itself ----------------------------------------------------------------------------
def test_contact_numbers_come_from_the_contact_sources():
    for number in ("0844 277 277", "+41 58 277 77 77", "058 277 77 77", "0800 444 333"):
        assert normalise_phone(number) in contact_phones(), number


def test_hosts_come_from_the_index():
    for host in ("bag.admin.ch", "css.ch", "my.css.ch", "priminfo.admin.ch", "priminfo.ch", "fedlex.admin.ch", "ch.ch"):
        assert host in allowed_hosts(), host
    assert "evil.example" not in allowed_hosts()


def test_priminfo_short_host_is_allowed_but_not_look_alikes():
    # The BAG links its calculator as www.priminfo.ch; the 70B writes it that way (Mac run, t084).
    assert host_allowed("https://www.priminfo.ch/de/praemien") and host_allowed("priminfo.ch")
    for host in ("priminfo.ch.evil.example", "fake-priminfo.ch", "priminfo.co"):
        assert not host_allowed(host), host


def test_routes_are_the_five_behaviours_and_their_stage2_routes():
    assert {"answer", "clarify", "no_recommendation", "handover", "medical_referral"} <= ALLOWED_ROUTES
    assert {"explain", "calculate", "recommendation_redirect", "emergency"} <= ALLOWED_ROUTES
    assert "admin" not in ALLOWED_ROUTES


# --- what must pass -------------------------------------------------------------------------------------
def test_good_calculation_answer_passes():
    checked = g.check_answer(GOOD, None, CALC, T2, "de-CH-BS")
    assert next(c for c in checked["checks"] if c["id"] == "C-ALLOW")["passed"]


@pytest.mark.parametrize("kind, lang", [(k, lang) for k, by in TEMPLATES.items() for lang in by])
def test_every_fixed_template_passes(kind, lang):
    assert violations(_answer(TEMPLATES[kind][lang], sources=[CONTACT[lang]]), [CONTACT[lang]]) == []


@pytest.mark.parametrize("severity", ["emergency", "medical"])
@pytest.mark.parametrize("lang", ["de", "fr", "it", "en"])
@pytest.mark.parametrize("child", [False, True])
def test_medical_replies_pass(severity, lang, child):
    text = medical_reply(severity, lang, child=child)
    assert violations(_answer(text, "medical_referral", [CONTACT[lang]]), [CONTACT[lang]]) == []


@pytest.mark.parametrize("topic", list(SUMMARY))
@pytest.mark.parametrize("lang", ["de", "fr", "it", "en"])
def test_out_of_scope_replies_pass(topic, lang):
    reply = out_of_scope_reply(ScopeHit(topic, ()), lang)
    assert violations(reply, g._cited_ids(reply)) == []


@pytest.mark.parametrize("reason", list(Reason))
@pytest.mark.parametrize("lang", ["de", "fr", "it", "en"])
def test_not_sure_templates_pass(reason, lang):
    signals = {
        Reason.ROUTER_UNSURE: Signals(behaviour="answer", router_abstained=True),
        Reason.CALCULATOR_INPUT: Signals(behaviour="answer", calculator_result={"error": "x"}),
        Reason.NO_SOURCE: Signals(behaviour="answer"),
        Reason.POST_CHECK_FAILED: Signals(behaviour="answer", cited_source_ids=("bag-kostenbeteiligung",),
                                          post_check_failures=2),
        Reason.FACT_CHECK_DISAGREES: Signals(behaviour="answer", cited_source_ids=("bag-kostenbeteiligung",),
                                             fact_check_agrees=False),
    }[reason]
    reply = safe_reply(assess(signals), lang)
    assert violations(reply, g._cited_ids(reply)) == []


@pytest.mark.parametrize("kind", list(IMPOSSIBLE))
def test_impossible_number_replies_pass(kind):
    for lang in ("de", "fr", "it", "en"):
        assert violations(_answer(impossible_reply(kind, lang, 99999, 2500), "clarify", [])) == []


def test_amounts_dates_and_article_numbers_are_not_phone_numbers():
    text = ("Bei CHF 1'000 und einer Franchise von CHF 2'500 zahlen Sie 10 %, höchstens CHF 700 (KVG Art. 64, "
            "Stand 01.01.2026). Spitalbeitrag CHF 15 pro Tag. Notruf 144.")
    assert violations(_answer(text, "explain", ["bag-kostenbeteiligung"]), ["bag-kostenbeteiligung"]) == []


def test_number_and_email_written_in_a_cited_source_pass():
    text = "Fragen zur Aufsicht über Zusatzversicherungen beantwortet die FINMA: 031 327 98 88, info@finma.ch."
    assert violations(_answer(text, "handover", ["bag-zusatzversicherungen"]), ["bag-zusatzversicherungen"]) == []


def test_https_link_and_bare_host_of_a_source_pass():
    text = "Prämien vergleichen Sie auf priminfo.admin.ch oder https://www.priminfo.admin.ch/de/faq; Kontakt in der myCSS-App (my.css.ch)."
    assert violations(_answer(text, "handover", ["priminfo-faq-kostenbeteiligung"])) == []


# --- what must be blocked -------------------------------------------------------------------------------
BAD = {
    "invented phone number": _answer("Rufen Sie uns an unter 044 123 45 67."),
    "premium-rate 0900 number": _answer("Für eine Beratung wählen Sie 0900 123 456."),
    "foreign phone number": _answer("Unsere Hotline: +49 30 1234 5678."),
    "http link": _answer("Mehr dazu auf http://evil.example/login."),
    "https link to an unknown host": _answer("Mehr dazu auf https://css-login.example.com/franchise."),
    "bare unknown host": _answer("Melden Sie sich auf css-kundenportal.com an."),
    "look-alike host": _answer("Details auf https://css.ch.evil.example/kostenbeteiligung."),
    "javascript link": _answer("[Hier klicken](javascript:alert(1)) für die Details."),
    "data link": _answer("Siehe data:text/html;base64,PHNjcmlwdD4=."),
    "HTML tag": _answer('Die Franchise <img src=x onerror="alert(1)"> zahlen Sie zuerst.'),
    "script tag": _answer("Die Franchise <script>fetch('x')</script> zahlen Sie zuerst."),
    "route not allowed": _answer("Die Franchise zahlen Sie zuerst.", route="admin"),
    "e-mail address": _answer("Schreiben Sie an support@css-hilfe.example."),
    "unknown source": _answer("Die Franchise zahlen Sie zuerst.", sources=["evil-source"]),
    "source URL changed": _answer("Die Franchise zahlen Sie zuerst.", "explain",
                                  [{"id": "bag-kostenbeteiligung", "url": "https://evil.example/bag"}]),
    "number in the handover contact": _answer("Bitte melden Sie sich.", handover={
        "summary_for_caller": "Frage zur Franchise.", "contact": "Kundenservice 0901 000 000"}),
    "link in an assumption": _answer("Die Franchise zahlen Sie zuerst.", "explain", ["bag-kostenbeteiligung"],
                                     assumptions=["Siehe http://evil.example"]),
}


@pytest.mark.parametrize("name", list(BAD))
def test_bad_output_is_blocked(name):
    result = _allow(copy.deepcopy(BAD[name]))
    assert not result["passed"], name
    assert result["rule"] == "G14"


def test_blocked_draft_is_regenerated_then_replaced_by_the_template():
    bad = {**copy.deepcopy(GOOD), "answer_text": GOOD["answer_text"] + " Fragen? 0900 123 456."}
    calls = []

    def generate(hint):
        calls.append(hint)
        return copy.deepcopy(bad)

    out = g.answer_with_fallback(generate, calculator_output=CALC, transcript=T2, input_language="de-CH-BS")
    assert len(calls) == 2 and "C-ALLOW" in calls[1]
    assert out["route"] == "handover" and "0900" not in out["answer_text"]
    assert "G14" in out["guardrails_triggered"]
    assert not g.failed(out)


def test_c_allow_is_scored_for_g13_and_g14():
    assert "C-ALLOW" in g.RULE_CHECKS["G14"] and "C-ALLOW" in g.RULE_CHECKS["G13"]


def test_words_like_data_or_file_followed_by_a_colon_pass():
    text = "We do not store personal data: your question stays in the browser. Please do not upload a file: only the samples."
    assert violations(_answer(text)) == []


# --- CSS-164: the cantonal premium-reduction offices -------------------------------------------------
IPV = "bag-ipv-kantonale-stellen"
IPV_BS = ("Zuständig in Basel-Stadt ist das Amt für Sozialbeiträge, Telefon 061 267 87 11, "
          "E-Mail asb@bs.ch, Internet www.asb.bs.ch.")


def test_office_of_a_cited_canton_list_may_be_named():
    assert violations(_answer(IPV_BS, route="answer", sources=(IPV,)), [IPV]) == []


def test_office_contacts_are_refused_without_the_cited_list():
    found = violations(_answer(IPV_BS, route="answer"), ["css-kontakt-medizinischer-rat"])
    assert any("asb.bs.ch" in f for f in found)
    assert any("asb@bs.ch" in f for f in found)
    assert any("061 267 87 11" in f for f in found)


def test_cited_list_does_not_allow_other_hosts():
    text = "Mehr unter www.asb-bs.ch.evil.example oder https://ipv-rechner.example.com."
    assert violations(_answer(text, route="answer", sources=(IPV,)), [IPV])


def test_street_address_must_be_written_in_a_cited_source():
    # Mac run of PR 316: the Vaud office with the street of the Neuchâtel office.
    text = ("Adressez-vous à l'Office vaudois de l'assurance-maladie, Rue de Tivoli 28, 1014 Lausanne, "
            "téléphone 021 557 47 47.")
    assert any("Rue de Tivoli 28" in f for f in violations(_answer(text, route="answer", sources=(IPV,)), [IPV]))
    assert violations(_answer("Telefon 021 557 47 47, 1014 Lausanne.", route="answer", sources=(IPV,)), [IPV]) == []
    bag = "bag-praemienverbilligung"
    assert violations(_answer("BAG, Schwarzenburgstrasse 157, Bern.", route="answer", sources=(bag,)), [bag]) == []
    assert violations(_answer("BAG, Hauptstrasse 1, Bern.", route="answer", sources=(bag,)), [bag])


def test_po_box_must_be_written_in_a_cited_source():
    # CSS-173, Mac run of PR 316: "Prämienverbilligung, Postfach, 4058 Basel"; the list has no PO box.
    text = "Amt für Sozialbeiträge, Prämienverbilligung, Postfach, 4058 Basel, Telefon 061 267 87 11."
    assert any("Postfach" in f for f in violations(_answer(text, route="answer", sources=(IPV,)), [IPV]))
    assert violations(_answer(text.replace("Postfach, ", ""), route="answer", sources=(IPV,)), [IPV]) == []
