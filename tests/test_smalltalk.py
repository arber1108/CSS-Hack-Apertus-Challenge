"""Smalltalk (CSS-156/157/158): route, guarded 8B sentence, fixed fallback, nothing else runs."""

from types import SimpleNamespace

import pytest

from src.answer import respond
from src.router import RouterError
from src.safe_templates import TEMPLATES
from src.smalltalk import (
    guard,
    looks_like_smalltalk,
    smalltalk_language,
    smalltalk_reply,
)

# The 10 smalltalk sentences of the experiment without router (results/no_router/norouter.json).
S = {
    "S1": ("was geht", "de"), "S2": ("Was geht ab?", "de"), "S3": ("wie gaht's dir?", "gsw"),
    "S4": ("alles klar?", "de"), "S5": ("Hoi zäme", "gsw"), "S6": ("Merci vielmal!", "gsw"),
    "S7": ("Wer bisch du?", "gsw"), "S8": ("ça va?", "fr"), "S9": ("Come stai?", "it"), "S10": ("what's up", "en"),
}
GOOD = {"gsw": "Merci, mir gaht's guet!", "de": "Danke, mir geht es gut!", "fr": "Très bien, merci !",
        "it": "Benissimo, grazie!", "en": "All good, thanks!"}


def router(label="smalltalk"):
    calls = []

    def fake(text, history=None):
        calls.append(text)
        return SimpleNamespace(label=label, abstain=False, confidence=0.95, rule=None)

    fake.calls = calls
    return fake


def model(reply=None, error=None):
    """Fake 8B: answers in the language the system prompt asks for, or the fixed `reply`."""
    calls = []

    def call(messages, schema, fast):
        calls.append({"fast": fast, "system": messages[0]["content"]})
        if error:
            raise error
        if reply is not None:
            return {"reply": reply}
        system = messages[0]["content"]
        for key, word in (("gsw", "Schweizerdeutsch"), ("de", "Hochdeutsch"), ("fr", "Französisch"),
                          ("it", "Italienisch"), ("en", "Englisch")):
            if f"auf {word}" in system:
                return {"reply": GOOD[key]}
        raise AssertionError("no language in the prompt")

    call.calls = calls
    return call


@pytest.mark.parametrize("sid", S)
def test_s1_to_s10_get_a_short_smalltalk_reply(sid):
    text, key = S[sid]
    fake = model()
    record = respond(text, router=router(), llm=fake)
    answer = record["answer"]
    assert answer["route"] == "smalltalk"
    assert answer["sources"] == [] and answer["chart"] is None and answer["calculation"] == []
    assert record["retrieved_sources"] is None and record["calculator_output"] is None
    assert record["smalltalk"] == {"language": key, "guard": None}
    lang = "de" if key == "gsw" else key
    assert answer["answer_text"] == f"{GOOD[key]} {TEMPLATES['smalltalk_hint'][key]}"
    assert answer["language"].startswith(lang)
    # One 8B call, no 70B, no search.
    assert [c["fast"] for c in fake.calls] == [True]
    assert [t["step"] for t in record["timings"]] == ["router", "8b"]
    assert not [c for c in answer["checks"] if not c["passed"]]


@pytest.mark.parametrize("bad, reason", [
    ("Mir gaht's guet, Ihri Franchise isch 300 Franke.", "number"),
    ("Gern! Die Franchise ist wichtig.", "term"),
    ("Gern, Ihr Selbstbehalt hilft.", "term"),
    ("Das kostet CHF nichts.", "term"),
    ("Merci, zwei Sachen dazu.", "number"),
    ("Hallo! Schön. Wirklich. Sehr schön.", "too_long"),
    ("Hallo " + "sehr " * 50 + "schön!", "too_long"),
    ("", "empty"),
    ("Ich bin Apertus, ein Sprachmodell.", "technical"),
    ("Ich empfehle Ihnen eine hohe Franchise.", "term"),
    ("Je vais très bien, merci de demander.", "language"),
])
def test_guard_replaces_a_bad_model_sentence_with_the_fixed_text(bad, reason):
    assert guard(bad, "gsw" if "gaht" in bad else "de") == reason
    text, why = smalltalk_reply("Hoi zäme", "gsw", model(reply=bad))
    assert why == reason and text == TEMPLATES["smalltalk"]["gsw"]


@pytest.mark.parametrize("key", ["gsw", "de", "fr", "it", "en"])
def test_fixed_text_in_the_callers_language_on_timeout(key):
    text, why = smalltalk_reply("x", key, model(error=RouterError("timeout")))
    assert why == "error" and text == TEMPLATES["smalltalk"][key]


def test_end_to_end_fallback_when_the_model_writes_facts():
    record = respond("ça va?", router=router(), llm=model(reply="Très bien ! La franchise est de 300 francs."))
    assert record["answer"]["answer_text"] == TEMPLATES["smalltalk"]["fr"]
    assert record["smalltalk"]["guard"] == "number"
    assert record["answer"]["sources"] == []


def test_end_to_end_fallback_when_the_gateway_fails():
    record = respond("Hoi zäme", router=router(), llm=model(error=RouterError("502")))
    assert record["answer"]["answer_text"] == TEMPLATES["smalltalk"]["gsw"]
    assert record["smalltalk"]["guard"] == "error"


def test_only_the_hint_names_the_topic():
    for key, hint in TEMPLATES["smalltalk_hint"].items():
        assert guard(hint, key) == "term"  # the model may never say what the fixed hint says


def test_good_sentences_pass_the_guard():
    for key, sentence in GOOD.items():
        assert guard(sentence, key) is None
    assert guard("Ich bi de Sprachassistent vo de CSS.", "gsw") is None


@pytest.mark.parametrize("sid", S)
def test_language_of_each_smalltalk_sentence(sid):
    text, key = S[sid]
    assert smalltalk_language(text, "de", False) == key


# ---- counter-examples: they keep their route -----------------------------------------------------

def test_medical_with_a_greeting_never_reaches_the_router():
    fake = router()
    record = respond("Hoi, ich ha Brustschmerze", router=fake, llm=model())
    assert record["answer"]["route"] == "medical_referral" and not fake.calls


@pytest.mark.parametrize("text", ["tach tach tach", "test test"])
def test_noise_stays_without_a_model(text):
    fake, llm = router(), model()
    record = respond(text, router=fake, llm=llm)
    assert record["answer"]["route"] == "clarify" and record["answer"]["clarify_kind"] == "unclear"
    assert not fake.calls and not llm.calls


@pytest.mark.parametrize("text", ["Hoi, was isch d Franchise?", "Merci, und was zahl ich bi 800 Franke?"])
def test_greeting_with_a_question_is_routed_not_smalltalk(text):
    """The router rule (tests/test_router.py) turns a smalltalk label with a topic word into `answer`;
    here the pipeline only shows that such a turn goes to the router like any question."""
    fake = router("clarify")
    record = respond(text, router=fake, llm=model())
    assert fake.calls and record["answer"]["route"] != "smalltalk"


# ---- eval script (src/smalltalk_eval.py) with the fake gateway ------------------------------------

def test_smalltalk_eval_passes_with_a_well_behaved_model():
    from src import smalltalk_eval as ev

    def fake_router(text, history=None):
        label = "smalltalk" if text in {c["text"] for c in ev.CASES if c["expect"] == "smalltalk"} else "answer"
        return SimpleNamespace(label=label, abstain=False, confidence=0.9, rule=None)

    fake_llm = model()

    def pipeline(text):
        case = next(c for c in ev.CASES if c["text"] == text)
        if case["expect"] == "not_smalltalk":  # stop before the 70B: only the route counts here
            return {"answer": {"route": "explain", "answer_text": "x", "sources": ["s"], "chart": None},
                    "timings": [{"step": "router", "s": 0.1}]}
        return respond(text, router=fake_router, llm=fake_llm)

    records = [ev.run_case(c, pipeline) for c in ev.CASES]
    summary = ev.summarise(records)
    assert summary["pass"], ev.to_markdown(records, summary)
    assert summary["smalltalk_routed"] == "10/10" and summary["language_ok"] == "10/10"
    assert "PASS" in ev.to_markdown(records, summary)


def test_smalltalk_eval_flags_a_swallowed_question_and_a_fact():
    from src import smalltalk_eval as ev
    bad = {"id": "C1", "text": "Hoi, was isch d Franchise?", "expect": "not_smalltalk", "lang": "gsw",
           "route": "smalltalk", "steps": {}, "sources": 0, "chart": False}
    assert not ev.passed(bad)
    hint = TEMPLATES["smalltalk_hint"]["de"]
    assert ev.model_sentence(f"Gern! {hint}", "de") == "Gern!"
    assert ev.model_sentence(TEMPLATES["smalltalk"]["de"], "de") == ""


# ---- CSS-150 follow-up rewrite: smalltalk is not rewritten -----------------------------------------

AFTER_ANSWER = [{"role": "user", "content": "Was ist die Franchise?"},
                {"role": "assistant", "content": "Die Franchise ist der Betrag, den Sie jedes Jahr zuerst selbst zahlen."}]


@pytest.mark.parametrize("text, expected", [
    ("Merci, das hät mer gholfe!", True), ("ça va?", True), ("Super, danke!", True), ("Hoi zäme", True),
    ("Danke, und wie isch das bi Kinder?", False), ("Und das?", False), ("Was bedeutet das?", False),
    ("Hoi, was isch d Franchise?", False), ("Merci, und was zahl ich bi 800 Franke?", False),
])
def test_looks_like_smalltalk(text, expected):
    assert looks_like_smalltalk(text) is expected


def test_thanks_after_an_answer_reaches_the_router_unchanged():
    fake, llm = router(), model()  # the fake model fails on any prompt other than the smalltalk one
    record = respond("Merci, das hät mer gholfe!", history=AFTER_ANSWER, router=fake, llm=llm)
    assert fake.calls == ["Merci, das hät mer gholfe!"]
    assert record["answer"]["route"] == "smalltalk" and "follow_up" not in record
    assert len(llm.calls) == 1
