"""The router: one Apertus call that sorts a customer turn into one of five labels.

    from src.router import route
    result = route("Welche Franchise söll ich näh?", history=[...])
    result.label        # "decline"
    result.probabilities  # {"answer": 0.01, "clarify": 0.02, "decline": 0.96, "emergency": 0.01}
    result.abstain      # True when the router was unsure and fell back to "clarify"
    result.rule         # not None when the medical rule decided (fixed reply, no model call)

No demo logic in here: the prompt lives in `prompt.json`, the settings come from
`RouterConfig` (environment variables), the HTTP call is injectable for tests.
Design and rationale: docs/router.md, docs/flow.md "Router call", arc42 AD4 and AD6.
"""

from __future__ import annotations

import json
import math
import re
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import httpx

from src.age_question import is_age_question
from src.router.config import RouterConfig
from src.router.errors import RouterError
from src.router.inputs import check_inputs
from src.router.medical import check_medical, is_cost_only
from src.router.recommendation import check_recommendation, is_premium_question

LABELS: tuple[str, ...] = ("answer", "clarify", "decline", "emergency", "smalltalk")  # smalltalk: CSS-156
FALLBACK_LABEL = "clarify"
# A medical label is never downgraded to "clarify": showing the medical pointer by mistake is cheap,
# missing an emergency is not.
NEVER_DOWNGRADE = ("emergency",)
PROMPT_FILE = Path(__file__).with_name("prompt.json")
# CSS-156: a turn the model calls `smalltalk` but that holds a number, a topic word or a cost word
# ("Hoi, was isch d Franchise?", "Merci, und was zahl ich bi 800?") is a real question: `answer` or
# `clarify`, whichever the model found more likely (not_smalltalk()).
# A greeting in front of a question must never swallow the question.
_SMALLTALK_TOPIC = re.compile(
    r"\d|\b(?:franchise|franschise|s[äe]lbstbehalt|kostenbeteiligung|jahresmaximum|quote-part|"
    r"franchigia|aliquota|deductible|co-?pay|pr[äa]e?mie|prime|premio|premium|"
    r"zahl|zale|kost|chost|chöscht|rechnung|rächnig|facture|fattura|bill|invoice|"
    r"versicher|assuran|assicura|insur|krankenkasse|kasse|caisse|cassa)",
    re.IGNORECASE,
)

Message = dict[str, str]
# (config, payload) -> parsed JSON of the chat completion. Replace in tests.
Transport = Callable[[RouterConfig, dict[str, Any]], dict[str, Any]]


@dataclass(frozen=True)
class RouterResult:
    label: str  # final label; "clarify" when the router abstained
    raw_label: str  # what the model chose before the confidence check
    probabilities: dict[str, float]  # over the five labels, sums to 1
    confidence: float  # probability of raw_label
    margin: float  # gap between the two most likely labels
    abstain: bool  # True: the router was unsure, label is "clarify"
    reason: str | None  # "low_confidence" | "small_margin" | "no_logprobs" | "smalltalk_topic_rule" | "age_question_not_clarify" | a pre-check rule | None
    model: str
    latency_ms: int
    # What a caller needs to read the result without knowing the thresholds.
    thresholds: dict[str, float] = field(default_factory=dict)
    # One sentence on why the model chose raw_label. None unless explain was requested (or it failed).
    explanation: str | None = None
    # Set when a deterministic rule decided instead of the model: {"name", "severity", "matched", "reply"}.
    rule: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_prompt(path: Path = PROMPT_FILE) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def build_messages(
    text: str, history: Sequence[Message] | None, prompt: dict[str, Any], history_turns: int
) -> list[Message]:
    labels = "\n".join(f"- `{name}`: {desc}" for name, desc in prompt["labels"].items())
    messages: list[Message] = [{"role": "system", "content": prompt["system"].replace("{labels}", labels)}]
    for shot in prompt["few_shots"]:
        messages.append({"role": "user", "content": _user_turn(shot["text"], shot.get("history"), history_turns)})
        messages.append({"role": "assistant", "content": shot["label"]})
    messages.append({"role": "user", "content": _user_turn(text, history, history_turns)})
    return messages


def _user_turn(text: str, history: Sequence[Message] | None, history_turns: int) -> str:
    text = text.strip()
    turns = [h for h in (history or []) if h.get("content", "").strip()][-history_turns:]
    if not turns:
        return text
    speaker = {"user": "Kunde", "assistant": "Bot"}
    lines = "\n".join(f"{speaker.get(h.get('role', ''), 'Kunde')}: {h['content'].strip()}" for h in turns)
    return f"Bisheriger Verlauf:\n{lines}\n\nAktuelle Äusserung des Kunden:\n{text}"


def build_payload(messages: list[Message], model: str) -> dict[str, Any]:
    return {
        "model": model,
        "messages": messages,
        "temperature": 0,
        "max_tokens": 5,
        # vLLM 0.23 on the gateway: "structured_outputs" with "choice" (guided_choice is ignored).
        "structured_outputs": {"choice": list(LABELS)},
        "logprobs": True,
        "top_logprobs": 5,
    }


def http_transport(config: RouterConfig, payload: dict[str, Any]) -> dict[str, Any]:
    if not config.api_key:
        raise RouterError("LLM_API_KEY is not set (see docs/setup-inference.md)")
    url = config.base_url.rstrip("/") + "/chat/completions"
    try:
        response = httpx.post(
            url,
            json=payload,
            headers={"Authorization": f"Bearer {config.api_key}"},
            timeout=config.timeout_s,
        )
        response.raise_for_status()
        return response.json()
    except httpx.HTTPError as error:
        raise RouterError(f"router call failed: {error}") from error


def label_probabilities(top_logprobs: Sequence[dict[str, Any]]) -> dict[str, float] | None:
    """Probability per label from the logprobs of the FIRST generated token.

    The labels are split into several tokens (`clar` + `ify`), so only the first token tells the
    labels apart. A token counts for a label when it is a prefix of that label and of no other.
    Probability mass of tokens that match no label is dropped, the rest is renormalised.
    Returns None when no label token is among the top logprobs.
    """
    mass = dict.fromkeys(LABELS, 0.0)
    for entry in top_logprobs:
        token = str(entry.get("token", "")).strip().lower()
        if not token:
            continue
        matches = [label for label in LABELS if label.startswith(token)]
        if len(matches) == 1:
            mass[matches[0]] += math.exp(float(entry["logprob"]))
    total = sum(mass.values())
    if total <= 0:
        return None
    return {label: value / total for label, value in mass.items()}


def not_smalltalk(probabilities: dict[str, float]) -> str:
    """The label for a `smalltalk` turn that holds a topic word (CSS-156): the most likely of `answer` and
    `clarify`. «Äh... d Franchise... zwöi... äh... d Rächnig...» is unclear, so it asks back (`clarify`)."""
    return "clarify" if probabilities.get("clarify", 0.0) > probabilities.get("answer", 0.0) else "answer"


def decide(
    raw_label: str, probabilities: dict[str, float] | None, config: RouterConfig
) -> tuple[str, bool, str | None, float, float, dict[str, float]]:
    """Apply the confidence rule. Returns label, abstain, reason, confidence, margin, probabilities."""
    if probabilities is None:
        # Model answered a valid label but gave no usable logprobs: we cannot judge confidence.
        probs = {label: 1.0 if label == raw_label else 0.0 for label in LABELS}
        return raw_label, False, "no_logprobs", 1.0, 1.0, probs
    ranked = sorted(probabilities.values(), reverse=True)
    confidence = probabilities[raw_label]
    margin = ranked[0] - ranked[1]
    reason = None
    if confidence < config.min_confidence:
        reason = "low_confidence"
    elif margin < config.min_margin:
        reason = "small_margin"
    if reason and raw_label not in NEVER_DOWNGRADE:
        return FALLBACK_LABEL, True, reason, confidence, margin, probabilities
    return raw_label, False, None, confidence, margin, probabilities


def build_explain_payload(
    text: str, history: Sequence[Message] | None, label: str, prompt: dict[str, Any], config: RouterConfig,
    abstain_note: str | None,
) -> dict[str, Any]:
    labels = "\n".join(f"- `{name}`: {desc}" for name, desc in prompt["labels"].items())
    system = (
        "Du erklärst die Entscheidung eines Routers für einen Versicherungs-Sprachassistenten. "
        "Der Router hat die Äusserung des Kunden einem Label zugeordnet. Erkläre in EINEM kurzen Satz "
        "auf Hochdeutsch (höchstens 25 Wörter), woran man das erkennt. Keine Beratung, keine Wiederholung "
        f"der Äusserung, nur der Grund.\n\nLabels:\n{labels}"
    )
    user = _user_turn(text, history, config.history_turns) + f"\n\nGewähltes Label: {label}"
    if abstain_note:
        user += f"\nHinweis: {abstain_note}"
    return {
        "model": config.model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": 0,
        "max_tokens": 80,
    }


def explain_choice(
    text: str, history: Sequence[Message] | None, result_label: str, raw_label: str, abstain: bool,
    prompt: dict[str, Any], config: RouterConfig, transport: Transport,
) -> str | None:
    """Second, unconstrained call. The label call stays untouched, so its logprobs stay clean.
    A failure here never fails the routing: the explanation is just missing."""
    note = None
    if abstain:
        note = (f"Das Modell war unsicher (es neigte zu `{raw_label}`), deshalb fragt der Bot zurück "
                f"(`{result_label}`). Erkläre, warum die Äusserung unklar oder uneindeutig ist.")
    payload = build_explain_payload(text, history, result_label, prompt, config, note)
    try:
        data = transport(config, payload)
        sentence = data["choices"][0]["message"]["content"].strip()
    except (RouterError, KeyError, IndexError, TypeError, AttributeError):
        return None
    return sentence or None


def route(
    text: str,
    history: Sequence[Message] | None = None,
    *,
    config: RouterConfig | None = None,
    transport: Transport | None = None,
    prompt: dict[str, Any] | None = None,
    explain: bool | None = None,
) -> RouterResult:
    """Sort one customer turn into answer | clarify | decline | emergency | smalltalk.

    `history` is the conversation so far as `[{"role": "user"|"assistant", "content": "..."}]`.
    A deterministic medical check (`medical.py`) runs first and does not call the model: a hit
    returns label `emergency`, `reason="medical_rule"` and the fixed reply in `result.rule`.
    A second check (`recommendation.py`) catches "does X pay off for me" questions the same way and
    returns `decline` with `reason="recommendation_rule"`. `explain=True` adds a one-sentence reason (second model call, extra latency); default from
    `ROUTER_EXPLAIN`. Raises `RouterError` when the model cannot be reached; the caller decides how to degrade
    (the HTTP endpoint answers 502).
    """
    if not text or not text.strip():
        raise ValueError("text must not be empty")
    config = config or RouterConfig.from_env()
    prompt = prompt or load_prompt()
    if config.medical_rules and (hit := check_medical(text)):
        want = config.explain if explain is None else explain
        return RouterResult(
            label="emergency",
            raw_label="emergency",
            probabilities={k: 1.0 if k == "emergency" else 0.0 for k in LABELS},
            confidence=1.0,
            margin=1.0,
            abstain=False,
            reason="medical_rule",
            model="rule:medical",
            latency_ms=0,
            thresholds={"min_confidence": config.min_confidence, "min_margin": config.min_margin},
            explanation=(
                "Feste Regel vor dem Modell: «" + "», «".join(hit.matched) + "» deutet auf ein medizinisches "
                "Anliegen hin, der Bot gibt keinen medizinischen Rat." if want else None
            ),
            rule={"name": "medical", "severity": hit.severity, "matched": list(hit.matched), "reply": hit.reply},
        )
    if config.recommendation_rules and (rec := check_recommendation(text)):
        want = config.explain if explain is None else explain
        return RouterResult(
            label="decline",
            raw_label="decline",
            probabilities={k: 1.0 if k == "decline" else 0.0 for k in LABELS},
            confidence=1.0,
            margin=1.0,
            abstain=False,
            reason="recommendation_rule",
            model="rule:recommendation",
            latency_ms=0,
            thresholds={"min_confidence": config.min_confidence, "min_margin": config.min_margin},
            explanation=(
                "Feste Regel vor dem Modell: «" + "», «".join(rec.matched) + "» zusammen mit einer Frage zur "
                "eigenen Situation ist eine Bitte um eine persönliche Empfehlung." if want else None
            ),
            rule={"name": "recommendation", "matched": list(rec.matched), "reply": None},
        )
    if config.input_rules and (inp := check_inputs(text, history)):
        want = config.explain if explain is None else explain
        return RouterResult(
            label="clarify",
            raw_label="clarify",
            probabilities={k: 1.0 if k == "clarify" else 0.0 for k in LABELS},
            confidence=1.0,
            margin=1.0,
            abstain=False,
            reason="input_rule",
            model="rule:inputs",
            latency_ms=0,
            thresholds={"min_confidence": config.min_confidence, "min_margin": config.min_margin},
            explanation=(
                f"Feste Regel vor dem Modell ({inp.rule_id}): «" + "», «".join(inp.matched) + "» lässt sich so "
                "nicht berechnen, deshalb wird nachgefragt." if want else None
            ),
            rule={"name": "inputs", "id": inp.rule_id, "check": inp.name, "matched": list(inp.matched), "reply": inp.reply,
                  "values": list(inp.values)},
        )
    messages = build_messages(text, history, prompt, config.history_turns)
    payload = build_payload(messages, config.model)

    started = time.perf_counter()
    data = (transport or http_transport)(config, payload)
    latency_ms = round((time.perf_counter() - started) * 1000)

    try:
        choice = data["choices"][0]
        raw_label = choice["message"]["content"].strip().lower()
    except (KeyError, IndexError, TypeError, AttributeError) as error:
        raise RouterError(f"unexpected response: {str(data)[:200]}") from error
    if raw_label not in LABELS:
        raise RouterError(f"model returned {raw_label!r}, not one of {LABELS}")

    try:
        top = choice["logprobs"]["content"][0]["top_logprobs"]
    except (KeyError, IndexError, TypeError):
        top = []
    probabilities = label_probabilities(top)
    label, abstain, reason, confidence, margin, probs = decide(raw_label, probabilities, config)
    if label == "emergency" and config.medical_rules and is_cost_only(text):
        # CSS-159 (t040): the model read "Diagnose Angina. Was zahle ich für den Arzt?" as an emergency. The
        # deterministic medical check above found nothing to refer, and the turn only asks what it costs: take
        # the best other label (the answer step still asks back when the amounts are missing).
        others = {k: v for k, v in probs.items() if k != "emergency"}
        label = max(others, key=others.get) if any(others.values()) else "clarify"
        abstain, reason = False, "cost_question_not_medical"
    if label == "decline" and is_premium_question(text):
        # CSS-166 (A37): "Wird mini Prämie billiger, wenn i en Sälbschtbehalt ha, oder nur mit dr Franchise?" asks
        # how the premium works, not what to choose: the answer step explains it with its sources.
        label, abstain, reason = "answer", False, "premium_question_not_recommendation"
    if label == "clarify" and raw_label in ("answer", "clarify") and is_age_question(text):
        # 5 Dec: "Ab welchem Alter kann ich die Versicherung meiner Eltern übernehmen?" came back `clarify` (91 %) or
        # abstained. The age rules are in the sources (src/age_question.py): the answer step explains them.
        label, abstain, reason = "answer", False, "age_question_not_clarify"
    if label == "smalltalk" and _SMALLTALK_TOPIC.search(text):
        label, reason = not_smalltalk(probs), "smalltalk_topic_rule"
    explanation = None
    if config.explain if explain is None else explain:
        explanation = explain_choice(
            text, history, label, raw_label, abstain, prompt, config, transport or http_transport
        )
    return RouterResult(
        label=label,
        raw_label=raw_label,
        probabilities={k: round(v, 4) for k, v in probs.items()},
        confidence=round(confidence, 4),
        margin=round(margin, 4),
        abstain=abstain,
        reason=reason,
        model=config.model,
        latency_ms=latency_ms,
        thresholds={"min_confidence": config.min_confidence, "min_margin": config.min_margin},
        explanation=explanation,
    )
