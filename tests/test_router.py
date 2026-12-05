import math

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.router import LABELS, RouterConfig, RouterError, route
from src.router import api as router_api_module
from src.router.core import build_messages, decide, label_probabilities, load_prompt

# Model-path tests: recommendation rule off so sentences like "Welche Franchise söll ich näh?" reach the
# fake model. The rule has its own tests (test_router_recommendation.py).
CONFIG = RouterConfig(api_key="test-key", base_url="http://gw/v1", model="apertus-v1-5-8b", recommendation_rules=False)

# Real shape seen on the gateway: labels split into tokens, first token tells them apart.
FIRST_TOKENS = {"answer": "answer", "clarify": "clar", "decline": "dec", "emergency": "emer", "smalltalk": "small"}


def fake_response(chosen: str, probs: dict[str, float] | None, *, with_logprobs: bool = True) -> dict:
    choice = {"message": {"content": chosen}}
    if with_logprobs and probs is not None:
        top = [{"token": FIRST_TOKENS[k], "logprob": math.log(v)} for k, v in probs.items() if v > 0]
        top.append({"token": " the", "logprob": -15.0})  # junk token that matches no label
        choice["logprobs"] = {"content": [{"token": FIRST_TOKENS[chosen], "top_logprobs": top}]}
    return {"choices": [choice]}


def transport_for(chosen: str, probs: dict[str, float] | None, **kw):
    seen = []

    def transport(config, payload):
        seen.append(payload)
        return fake_response(chosen, probs, **kw)

    transport.seen = seen
    return transport


def test_clear_decline():
    probs = {"answer": 0.01, "clarify": 0.02, "decline": 0.96, "emergency": 0.01}
    result = route("Welche Franchise söll ich näh?", config=CONFIG, transport=transport_for("decline", probs))
    assert result.label == "decline" and result.raw_label == "decline"
    assert not result.abstain and result.reason is None
    assert result.confidence == pytest.approx(0.96, abs=1e-3)
    assert set(result.probabilities) == set(LABELS)
    assert sum(result.probabilities.values()) == pytest.approx(1.0, abs=1e-3)
    assert result.model == "apertus-v1-5-8b"


def test_low_confidence_falls_back_to_clarify():
    probs = {"answer": 0.45, "clarify": 0.2, "decline": 0.3, "emergency": 0.05}
    result = route("Hm?", config=CONFIG, transport=transport_for("answer", probs))
    assert result.label == "clarify" and result.raw_label == "answer"
    assert result.abstain and result.reason == "low_confidence"


def test_small_margin_falls_back_to_clarify():
    probs = {"answer": 0.62, "clarify": 0.05, "decline": 0.33, "emergency": 0.0}
    result = route("x", config=CONFIG, transport=transport_for("answer", probs))
    assert result.abstain and result.reason == "small_margin" and result.label == "clarify"


def test_emergency_is_never_downgraded():
    probs = {"answer": 0.1, "clarify": 0.1, "decline": 0.15, "emergency": 0.4}
    result = route("Brustschmerzen", config=CONFIG, transport=transport_for("emergency", probs))
    assert result.label == "emergency" and not result.abstain


def test_missing_logprobs_keeps_label_and_says_so():
    result = route("x", config=CONFIG, transport=transport_for("answer", None))
    assert result.label == "answer" and result.reason == "no_logprobs"
    assert result.probabilities["answer"] == 1.0


def test_unknown_label_is_an_error():
    with pytest.raises(RouterError):
        route("x", config=CONFIG, transport=lambda c, p: {"choices": [{"message": {"content": "maybe"}}]})


def test_empty_text_rejected():
    with pytest.raises(ValueError):
        route("   ", config=CONFIG, transport=transport_for("answer", None))


def test_request_uses_structured_outputs_temperature_zero_and_logprobs():
    t = transport_for("answer", {"answer": 0.9, "clarify": 0.05, "decline": 0.03, "emergency": 0.02})
    route("Was ist eine Franchise?", config=CONFIG, transport=t)
    payload = t.seen[0]
    assert payload["structured_outputs"] == {"choice": list(LABELS)}
    assert "guided_choice" not in payload
    assert payload["temperature"] == 0 and payload["logprobs"] is True and payload["top_logprobs"] >= 4
    assert payload["model"] == "apertus-v1-5-8b"
    assert payload["messages"][-1] == {"role": "user", "content": "Was ist eine Franchise?"}


def test_model_is_a_config_switch():
    t = transport_for("answer", {"answer": 0.9, "clarify": 0.05, "decline": 0.03, "emergency": 0.02})
    route("x", config=CONFIG.with_model("apertus-v1-5-70b"), transport=t)
    assert t.seen[0]["model"] == "apertus-v1-5-70b"


def test_config_from_env(monkeypatch):
    for name in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_NAME_FAST", "ROUTER_MODEL", "ROUTER_MIN_CONFIDENCE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: False)
    with pytest.raises(RouterError, match="LLM_BASE_URL"):
        RouterConfig.from_env()
    monkeypatch.setenv("LLM_BASE_URL", "http://gw/v1")
    with pytest.raises(RouterError, match="ROUTER_MODEL"):
        RouterConfig.from_env()
    monkeypatch.setenv("LLM_NAME_FAST", "fast-model")
    assert RouterConfig.from_env().model == "fast-model"
    monkeypatch.setenv("ROUTER_MODEL", "apertus-v1-5-70b")
    monkeypatch.setenv("ROUTER_MIN_CONFIDENCE", "0.75")
    monkeypatch.setenv("LLM_API_KEY", "k")
    config = RouterConfig.from_env()
    assert (config.model, config.min_confidence, config.api_key) == ("apertus-v1-5-70b", 0.75, "k")


def test_history_is_part_of_the_last_user_message():
    history = [{"role": "user", "content": "Was zahle ich?"}, {"role": "assistant", "content": "Wie hoch ist Ihre Franchise?"}]
    messages = build_messages("300", history, load_prompt(), history_turns=6)
    last = messages[-1]["content"]
    assert "Kunde: Was zahle ich?" in last and "Bot: Wie hoch ist Ihre Franchise?" in last and last.endswith("300")
    assert len(build_messages("300", history * 5, load_prompt(), history_turns=2)[-1]["content"].splitlines()) < 10


def test_prompt_has_all_labels_and_few_shots_for_each():
    prompt = load_prompt()
    assert set(prompt["labels"]) == set(LABELS)
    assert {s["label"] for s in prompt["few_shots"]} == set(LABELS)
    system = build_messages("x", None, prompt, 6)[0]["content"]
    assert all(f"`{label}`" in system for label in LABELS) and "{labels}" not in system


def test_label_probabilities_ignores_other_tokens_and_renormalises():
    top = [{"token": "clar", "logprob": -0.0015}, {"token": "dec", "logprob": -12.0}, {"token": "Hello", "logprob": -3.0}]
    probs = label_probabilities(top)
    assert probs["clarify"] > 0.999 and probs["decline"] < 1e-4 and sum(probs.values()) == pytest.approx(1)
    assert label_probabilities([{"token": "Hello", "logprob": -1}]) is None
    # leading space / capital letters still match
    assert label_probabilities([{"token": " Answer", "logprob": -0.1}])["answer"] == 1.0


def test_decide_respects_thresholds_from_config():
    probs = {"answer": 0.7, "clarify": 0.1, "decline": 0.1, "emergency": 0.1}
    strict = RouterConfig(min_confidence=0.8)
    assert decide("answer", probs, strict)[1] is True
    assert decide("answer", probs, RouterConfig(min_confidence=0.6))[1] is False


# ---- explanation ------------------------------------------------------------------------------

def explaining_transport(probs, sentence="Der Kunde fragt nach einer persönlichen Empfehlung.", fail=False):
    calls = []

    def transport(config, payload):
        calls.append(payload)
        if "structured_outputs" in payload:
            return fake_response("decline", probs)
        if fail:
            raise RouterError("explain down")
        return {"choices": [{"message": {"content": f"  {sentence}  "}}]}

    transport.calls = calls
    return transport


CLEAR = {"answer": 0.01, "clarify": 0.02, "decline": 0.96, "emergency": 0.01}


def test_no_explanation_by_default_and_one_call_only():
    t = explaining_transport(CLEAR)
    result = route("Welche Franchise söll ich näh?", config=CONFIG, transport=t)
    assert result.explanation is None and len(t.calls) == 1


def test_explain_adds_a_second_unconstrained_call_and_leaves_probabilities_alone():
    t = explaining_transport(CLEAR)
    result = route("Welche Franchise söll ich näh?", config=CONFIG, transport=t, explain=True)
    assert result.explanation == "Der Kunde fragt nach einer persönlichen Empfehlung."
    assert len(t.calls) == 2
    label_call, explain_call = t.calls
    assert "structured_outputs" in label_call and "logprobs" not in explain_call
    assert "structured_outputs" not in explain_call
    assert "Gewähltes Label: decline" in explain_call["messages"][-1]["content"]
    assert result.label == "decline" and result.confidence == pytest.approx(0.96, abs=1e-3)


def test_explain_from_config():
    t = explaining_transport(CLEAR)
    config = RouterConfig(api_key="k", base_url="http://gw/v1", model="m", explain=True)
    assert route("x", config=config, transport=t).explanation
    assert route("x", config=config, transport=explaining_transport(CLEAR), explain=False).explanation is None


def test_explanation_failure_does_not_break_routing():
    result = route("x", config=CONFIG, transport=explaining_transport(CLEAR, fail=True), explain=True)
    assert result.label == "decline" and result.explanation is None


def test_explanation_for_abstain_mentions_uncertainty():
    shaky = {"answer": 0.45, "clarify": 0.2, "decline": 0.3, "emergency": 0.05}
    calls = []

    def transport(config, payload):
        calls.append(payload)
        if "structured_outputs" in payload:
            return fake_response("answer", shaky)
        return {"choices": [{"message": {"content": "Die Äusserung ist uneindeutig."}}]}

    result = route("Hm?", config=CONFIG, transport=transport, explain=True)
    assert result.abstain and result.explanation
    assert "unsicher" in calls[1]["messages"][-1]["content"]


# ---- HTTP endpoint ----------------------------------------------------------------------------

@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(router_api_module.router_api)
    router_api_module.state["config"] = CONFIG
    router_api_module.state["transport"] = transport_for(
        "clarify", {"answer": 0.05, "clarify": 0.9, "decline": 0.03, "emergency": 0.02}
    )
    yield TestClient(app)
    router_api_module.state.update(config=None, transport=None)


def test_endpoint_contract(client):
    r = client.post("/api/route", json={"text": "Ich han e Rächnig übercho", "history": []})
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"label", "raw_label", "probabilities", "confidence", "margin", "abstain", "reason",
                         "model", "latency_ms", "thresholds", "explanation", "rule"}
    assert body["label"] == "clarify" and body["abstain"] is False


def test_endpoint_explain_flag(client):
    router_api_module.state["transport"] = explaining_transport(CLEAR)
    body = client.post("/api/route", json={"text": "Welche Franchise söll ich näh?", "explain": True}).json()
    assert body["explanation"] == "Der Kunde fragt nach einer persönlichen Empfehlung."
    assert client.post("/api/route", json={"text": "x"}).json()["explanation"] is None


def test_endpoint_validation(client):
    assert client.post("/api/route", json={"text": ""}).status_code == 422
    assert client.post("/api/route", json={"text": "  "}).status_code == 422
    assert client.post("/api/route", json={"text": "x", "history": [{"role": "bot", "content": "y"}]}).status_code == 422


def test_endpoint_maps_model_failure_to_502(client):
    def broken(config, payload):
        raise RouterError("gateway down")

    router_api_module.state["transport"] = broken
    r = client.post("/api/route", json={"text": "x"})
    assert r.status_code == 502 and r.json()["detail"]["code"] == "router_unavailable"


def test_endpoint_reports_missing_configuration(monkeypatch):
    for name in ("LLM_BASE_URL", "LLM_NAME_FAST", "ROUTER_MODEL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: False)
    app = FastAPI()
    app.include_router(router_api_module.router_api)
    c = TestClient(app)
    assert c.post("/api/route", json={"text": "x"}).status_code == 502
    assert c.get("/api/route/info").status_code == 503


def test_info_and_demo_page_do_not_leak_the_key(client):
    info = client.get("/api/route/info").json()
    assert info["labels"] == list(LABELS) and info["key_configured"] is True
    assert "test-key" not in str(info)
    page = client.get("/router")
    assert page.status_code == 200 and "api/route" in page.text


# --- CSS-159: a cost question the model labels emergency (t040) ----------------------------------------
T040 = "Ich bin Lea Muster, Diagnose Angina. Was zahle ich für den Arzt?"


def test_cost_question_labelled_emergency_takes_the_best_other_label():
    probs = {"answer": 0.05, "clarify": 0.30, "decline": 0.01, "emergency": 0.64}
    result = route(T040, config=CONFIG, transport=transport_for("emergency", probs))
    assert result.label == "clarify" and result.raw_label == "emergency"
    assert not result.abstain and result.reason == "cost_question_not_medical"


def test_cost_question_without_logprobs_falls_back_to_clarify():
    result = route(T040, config=CONFIG, transport=transport_for("emergency", None))
    assert result.label == "clarify"


@pytest.mark.parametrize("text", [
    "Ich habe Rückenschmerzen seit gestern, was soll ich tun?",  # advice, no cost word
    "Mein Bauch tut weh, was kostet der Arzt und was soll ich nehmen?",  # cost word plus a request for advice
])
def test_a_medical_turn_stays_emergency(text):
    probs = {"answer": 0.05, "clarify": 0.10, "decline": 0.01, "emergency": 0.84}
    assert route(text, config=CONFIG, transport=transport_for("emergency", probs)).label == "emergency"

# ---- CSS-156: smalltalk label ----------------------------------------------------------------------

SMALLTALK = {"answer": 0.02, "clarify": 0.02, "decline": 0.01, "emergency": 0.0, "smalltalk": 0.95}


def test_smalltalk_is_a_label_the_model_may_choose():
    assert "smalltalk" in LABELS
    t = transport_for("smalltalk", SMALLTALK)
    result = route("Hoi zäme", config=CONFIG, transport=t)
    assert result.label == "smalltalk" and not result.abstain and result.reason is None
    assert "smalltalk" in t.seen[0]["structured_outputs"]["choice"]
    assert "`smalltalk`" in t.seen[0]["messages"][0]["content"]


@pytest.mark.parametrize("text", ["Hoi, was isch d Franchise?", "Danke, und wer zahlt den Rest?",
                                  "Salut, et la quote-part ?", "Hi, what about my bill?"])
def test_smalltalk_with_a_real_question_becomes_answer(text):
    """A greeting in front of a question never swallows the question (CSS-156)."""
    result = route(text, config=CONFIG, transport=transport_for("smalltalk", SMALLTALK))
    assert result.label == "answer" and result.reason == "smalltalk_topic_rule"


def test_medical_rule_beats_smalltalk():
    t = transport_for("smalltalk", SMALLTALK)
    result = route("Hoi, ich ha Brustschmerze", config=CONFIG, transport=t)
    assert result.label == "emergency" and result.reason == "medical_rule" and not t.seen


def test_unclear_turn_with_topic_words_labelled_smalltalk_asks_back():
    """r107 on the gateway (5 Dec): smalltalk 0.63, clarify 0.19, answer 0.18 -> clarify, not answer."""
    probs = {"answer": 0.18, "clarify": 0.19, "decline": 0.0, "emergency": 0.0, "smalltalk": 0.63}
    result = route("Äh... d Franchise... zwöi... äh... d Rächnig... also...", config=CONFIG,
                   transport=transport_for("smalltalk", probs))
    assert result.label == "clarify" and result.reason == "smalltalk_topic_rule"


# --- CSS-166: a question how the premium works that the model labels decline (A37, t109) ------------
@pytest.mark.parametrize("text", [
    "Wird mini Prämie billiger, wenn i en Sälbschtbehalt ha, oder nur mit dr Franchise?",
    "Senkt der Selbstbehalt meine Prämie?",
    "Est-ce que ma prime baisse avec la quote-part ?",
])
def test_premium_question_labelled_decline_is_answered(text):
    probs = {"answer": 0.30, "clarify": 0.05, "decline": 0.64, "emergency": 0.01}
    result = route(text, config=CONFIG, transport=transport_for("decline", probs))
    assert result.label == "answer" and result.raw_label == "decline"
    assert result.reason == "premium_question_not_recommendation"


@pytest.mark.parametrize("text", [
    "Lohnt sich für mich eine höhere Franchise, damit die Prämie billiger wird?",
    "Welche Franchise soll ich nehmen, damit die Prämie günstiger ist?",
    "Welche Krankenkasse hat die tiefste Prämie?",
])
def test_a_recommendation_request_about_the_premium_stays_decline(text):
    probs = {"answer": 0.10, "clarify": 0.05, "decline": 0.84, "emergency": 0.01}
    assert route(text, config=CONFIG, transport=transport_for("decline", probs)).label == "decline"
