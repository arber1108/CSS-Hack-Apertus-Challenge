"""CSS-111: a Franchise (and adult/child) picked in the context bar reaches the bot.

The real router runs with its rules (input rules G10-R1..R5, recommendation rule) and a fake model
that would say "answer"; the 8B extractor and the 70B are fakes too. No gateway. For each profile and
question the bot must not ask for the Franchise and must calculate with the picked one.
"""

import json
import math
import re
from decimal import Decimal

import pytest

from src import answer as pipeline
from src.answer import respond
from src.profile import Profile
from src.router import RouterConfig, route

CONFIG = RouterConfig(api_key="k", base_url="http://gw/v1", model="apertus-v1-5-8b")
TOKENS = {"answer": "answer", "clarify": "clar", "decline": "dec", "emergency": "emer"}


def _model_says(label: str):
    """Router transport: the classifier picks `label` with 0.97."""
    probs = {k: (0.97 if k == label else 0.01) for k in TOKENS}

    def transport(config, payload):
        top = [{"token": TOKENS[k], "logprob": math.log(v)} for k, v in probs.items()]
        return {"choices": [{"message": {"content": label},
                             "logprobs": {"content": [{"token": TOKENS[label], "top_logprobs": top}]}}]}

    return transport


def real_router(label: str = "answer"):
    seen = []

    def router(text, history=None):
        seen.append(text)
        return route(text, history, config=CONFIG, transport=_model_says(label))

    router.seen = seen
    return router


_BILL = re.compile(r"(?:^|\D)(\d{1,3}(?:['’ ]\d{3})+|\d{3,5})(?!\d)")


def fake_llm(bill: int | None = None):
    """8B extractor: reads the bill, and a Franchise only when the caller names one in this turn
    (the bar's is never guessed). 70B: a short answer without numbers, so the output checks stay quiet."""
    calls = {"extract": 0, "answer": 0}

    def llm(messages, schema, fast):
        if fast and "question" in schema.get("properties", {}):
            return {}  # CSS-150: the follow-up rewrite, not the extractor
        if fast:
            calls["extract"] += 1
            caller = messages[-1]["content"].rsplit("<caller>", 1)[-1]
            named = re.search(r"franchi\w*\s+(\d+)", caller, re.I)
            return {"needs_calculation": True, "bill": bill, "deductible": int(named.group(1)) if named else None}
        calls["answer"] += 1
        return {"answer_text": "Die Aufteilung sehen Sie in der Rechnung unten.", "sources": ["bag-kostenbeteiligung"],
                "assumptions": [], "uncertainty": None, "not_covered": False}

    llm.calls = calls
    return llm


PROFILES = {
    "adult 300": Profile(deductible=300),
    "adult 2500, 500 paid": Profile(deductible=2500, paid=Decimal(500)),
    "child 100": Profile(deductible=100, is_child=True),
}
HISTORY = [{"role": "user", "content": "Rechnung 1200 Franken, was zahle ich?"},
           {"role": "assistant", "content": "Die Aufteilung sehen Sie in der Rechnung unten."}]
QUESTIONS = [
    ("Rechnung 800, was zahle ich?", "de", None, 800),
    ("Was zahle ich bei 1'200 Franken?", "de", None, 1200),
    ("Und wenn es 2'000 sind?", "de", HISTORY, 2000),
    ("Facture de 800, combien je paie ?", "fr", None, 800),
    ("Fattura di 800, quanto pago?", "it", None, 800),
    ("Was zahle ich bei 800?", "de", None, 800),
    ("I ha e Rächnig vo 800 Franke, was mues i zahle?", "de", None, 800),
]


@pytest.fixture(autouse=True)
def tool_args(monkeypatch):
    """The arguments the calculator gets (its output does not repeat the Franchise)."""
    seen: list[dict] = []
    real = pipeline.run_tool

    def spy(args):
        seen.append(dict(args))
        return real(args)

    monkeypatch.setattr(pipeline, "run_tool", spy)
    return seen


def _asks_for_franchise(record: dict) -> bool:
    answer = record["answer"]
    return answer["route"] == "clarify" and bool(re.search(r"franchi", answer["answer_text"], re.I))


@pytest.mark.parametrize("profile_name", PROFILES)
@pytest.mark.parametrize(("question", "lang", "history", "bill"), QUESTIONS)
def test_picked_franchise_is_used_and_never_asked_for(profile_name, question, lang, history, bill, tool_args):
    profile = PROFILES[profile_name]
    router, llm = real_router(), fake_llm(bill)
    record = respond(question, lang, history, profile=profile, llm=llm, router=router)
    assert not _asks_for_franchise(record), record["answer"]["answer_text"]
    assert record["answer"]["route"] != "clarify", record["answer"]
    calc = record["calculator_output"]
    assert calc and "error" not in calc, calc
    (args,) = tool_args
    assert Decimal(args["deductible"]) == profile.deductible
    assert bool(args.get("is_child")) == profile.is_child
    assert Decimal(args["bill"]) == bill == Decimal(calc["bill"])
    if profile.paid:
        assert Decimal(args["deductible_used"]) == profile.deductible_used
    assert llm.calls["extract"] == 1  # the extractor is not skipped when the bar has a Franchise


@pytest.mark.parametrize("profile_name", PROFILES)
def test_streaming_path_uses_the_picked_franchise(profile_name, tool_args):
    profile = PROFILES[profile_name]
    shown = []

    def stream(messages, schema):
        raw = json.dumps({"answer_text": "Die Aufteilung sehen Sie in der Rechnung unten.",
                          "sources": ["bag-kostenbeteiligung"], "assumptions": [], "uncertainty": None,
                          "not_covered": False})
        yield from (raw[i:i + 9] for i in range(0, len(raw), 9))

    record = respond("Rechnung 800, was zahle ich?", "de", profile=profile, llm=fake_llm(800),
                     router=real_router(), on_text=shown.append, stream=stream)
    assert not _asks_for_franchise(record)
    assert Decimal(tool_args[0]["deductible"]) == profile.deductible
    assert bool(tool_args[0].get("is_child")) == profile.is_child
    assert shown  # the answer was streamed


def test_without_a_profile_the_bot_still_asks_for_the_franchise():
    llm = fake_llm(800)
    record = respond("Rechnung 800, was zahle ich?", "de", llm=llm, router=real_router())
    assert _asks_for_franchise(record)
    assert record["calculator_output"] is None


def test_the_franchise_named_in_this_turn_wins_over_the_bar(tool_args):
    router = real_router()
    record = respond("Franchise 1000, Rechnung 800, was zahle ich?", "de", profile=Profile(deductible=300),
                     llm=fake_llm(800), router=router)
    assert Decimal(tool_args[0]["deductible"]) == 1000
    assert record["calculator_output"]["deductible_part"] == "800.00"
    assert "Meine Franchise ist 300" not in router.seen[0]  # the bar sentence is left out


def test_a_choice_question_stays_no_recommendation_with_a_profile():
    record = respond("Soll ich eine höhere Franchise wählen?", "de", profile=Profile(deductible=300),
                     llm=fake_llm(), router=real_router())
    # The recommendation rule decides before the router; no calculation, no question about the Franchise.
    assert record["router"] is None
    assert record["answer"]["route"] in ("no_recommendation", "handover")
    assert record["calculator_output"] is None and not _asks_for_franchise(record)
