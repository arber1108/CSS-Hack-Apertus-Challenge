# Router: how to use and integrate it

The router sorts one customer turn into `answer`, `clarify`, `decline`, `emergency` or `smalltalk` with one
call to Apertus. It is a self-contained package (`src/router/`) with no dependency on the rest of
the app, so the main app only calls `route(...)` or the HTTP endpoint. Why and where it sits in the
flow: [flow.md](flow.md#router-call-tested-on-the-gateway-4-dec-2026), [arc42 AD4 and AD6](architecture/09-architecture-decisions.md).
Measurements: [router-evaluation.md](router-evaluation.md).

| Label | Meaning | Next step in the flow |
|---|---|---|
| `answer` | Clear question, can be answered or calculated with sources | RAG, calculator, Apertus 70B |
| `clarify` | Information is missing, or the router was unsure (`abstain`) | Apertus phrases a clarifying question |
| `decline` | Wants a personal recommendation (deductible, model, insurer) | Neutral factors and a next step, no recommendation |
| `emergency` | Medical emergency or medical question (symptoms, medicines) | Fixed wording: 144 and CSS telemedicine, no medical advice, nothing is forwarded |
| `smalltalk` | Only smalltalk: greeting, "how are you", thanks, goodbye, "who are you" (CSS-156) | One short 8B sentence plus a fixed hint, guarded in code (`src/smalltalk.py`, CSS-157); no 70B, no search, no sources, no chart |

**Smalltalk (CSS-156, 5 Dec).** Before, «was geht», «Hoi zäme» or «Merci vielmal!» were `answer`
and the 70B wrote 5 to 7 s about Franchise and Selbstbehalt. Pure noise ("test test", "tach tach
tach", `src/noise.py`) is still caught before the router without any model. A greeting in front of
a real question never becomes `smalltalk`: the prompt says so, and in code a `smalltalk` label on a
turn with a digit, a topic word (Franchise, Selbstbehalt, Prämie ...) or a cost word (zahlen,
Rechnung, Kasse ...) becomes `answer` (`reason: "smalltalk_topic_rule"`). The medical, recommendation
and input rules still run first; medical always wins. The follow-up rewrite (CSS-150) skips a
short turn that is only smalltalk phrases («Merci, das hät mer gholfe!», «ça va?»), because its
"das" or "ça" points back by wording only (`looks_like_smalltalk` in `src/smalltalk.py`).

Labels and routing follow [guardrails.md](guardrails.md) section 2. The router is **not** asked
about everything: the input check L0 sets `handover` in code for personal data (test case 10), and
"no source" in retrieval sets `handover` for out-of-scope questions (G3, G13). So a question
about supplementary insurance gets the label `answer` here, and retrieval hands it over. A cost
question that only mentions a medical word ("bin krank, was kostet der Arzt?") stays `answer`.

## Recommendation pre-check (deterministic, before the model)

`src/router/recommendation.py`: a recommendation word ("lohnt sich", "besser", "soll ich", "vaut la
peine", "ai-je intérêt") plus a choice object (Franchise, model, insurer) plus a first-person marker
gives `decline`, `reason: "recommendation_rule"`, `model: "rule:recommendation"`, no model call
(`rule.reply` is `null`: the wording comes from the flow, G1). It was added because the 8B routed
"Lohnt sich eine hohe Franchise, wenn ich selten zum Arzt gehe?" to `answer` (see
[router-evaluation.md](router-evaluation.md)). A general question ("Wie funktioniert eine höhere
Franchise?") has no recommendation word and goes to the model. Wording that the rule misses is left
to the model; extend the lists with a positive and a negative test. Order: medical rule, then
recommendation rule, then the model. Switch off: `ROUTER_RECOMMENDATION_RULES=false`.

## Input pre-check (deterministic, before the model)

`src/router/inputs.py` (guardrails G10-R1 to G10-R8): numbers that cannot be calculated give
`clarify`, `reason: "input_rule"`, `model: "rule:inputs"`, no model call, and a fixed clarifying
question in `rule.reply` (DE/FR/IT). R1 invalid Franchise (e.g. 350; children 0 to 600 are valid),
R2 more Franchise already used than the Franchise, R3 asks what they pay with a Franchise but no
bill amount, R4 asks what they pay with amounts but no Franchise, R5 asks what they pay for their own bill with no amount at all (T8; the reply also explains Franchise and Selbstbehalt in two sourced sentences). R6 to R8 (CSS-108) catch numbers that cannot be true: Selbstbehalt paid above CHF 700, an own share above the bill, a negative amount; R1, R2 and R6 to R8 reply with the sourced `IMPOSSIBLE` texts of `src/safe_templates.py`, and `rule.values` carries the caller's number and the limit so `src.answer` can write the reply in the caller's language. Added because the 8B routed these to `answer` on the synthetic text test set
(CSS-47, t036, t037, t077; R4 for t034, t078 after the prompt change). Order: medical rule, recommendation rule, input rule, then the model.
Switch off: `ROUTER_INPUT_RULES=false`.

The recommendation rule also skips text where the caller says they want no recommendation
("ohne Empfehlung", "sans recommandation") and only asks for a calculation; the prompt says a
what-if calculation for named Franchises is `answer` (CSS-47 t031, guardrails G1).

## Medical pre-check (deterministic, before the model)

`src/router/medical.py` checks the text with keyword lists (DE, Swiss German as STT spells it, FR,
IT, typo tolerant) **before** the model is called, so a medical case does not depend on the model.
A hit returns label `emergency`, `reason: "medical_rule"`, `model: "rule:medical"`, no model call, and
a fixed reply in `rule.reply` (no advice; CSS telemedicine 24/7 +41 58 277 77 77, own doctor, 144
named first when the words are severe: chest pain, breathing, unconscious, heavy bleeding,
poisoning, suicide). Numbers come from `src/knowledge/css-kontakt-medizinischer-rat.md`; wording
from [guardrails.md](guardrails.md) section 6 (the Italian text is ours and needs a check).

Reported case: "Ich starken durchfall gerade. Was machen ich bin auf WC" was routed to `answer` at over 90 %
by the model. Now the rule catches it, and the prompt also describes symptoms plus "what should I
do" as `emergency`.

The other way round (CSS-159): after PR 273 the model labelled t040 ("Ich bin Lea Muster, Diagnose Angina. Was
zahle ich für den Arzt?") `emergency`. When the model says `emergency` but the turn is a cost question without a
request for advice (`is_cost_only`, the same word lists as the rule), the router takes the best other label
(`reason: "cost_question_not_medical"`). Real emergencies and advice requests never get there: the rule catches
them before the model.

The same for `decline` (CSS-166): on main after PR 273 and the smalltalk label, the model labelled A37 / t109
("Wird mini Prämie billiger, wenn i en Sälbschtbehalt ha, oder nur mit dr Franchise?") `decline`. A question
whether the premium changes with the Selbstbehalt or the Franchise, with no own-choice wording (lohnt sich,
soll ich, empfehlen, besser) and no hit of the recommendation rule (`is_premium_question`), becomes `answer`
(`reason: "premium_question_not_recommendation"`); the answer explains that only the Franchise and the model
change the premium (CSS-134).

The same for `clarify` on an age question (5 Dec, Alperen's widget test): "Ab welchem Alter kann ich die
Versicherung meiner Eltern übernehmen?" came back `clarify` (91 %) or abstained. A question about the age from which
a caller manages their own insurance or pays the adult cost sharing, in DE, Swiss German, FR, IT or EN, with no
amount besides the age (`is_age_question`, `src/age_question.py`), becomes `answer`
(`reason: "age_question_not_clarify"`). `src/answer.py` does the same on the rewritten question, also when the
context bar adds a Franchise to the router text, and gives the 70B the age pages and a brief.

A cost question that only mentions an illness ("Ich bin krank, was kostet der Arzt?", "Medikament,
40 %") is **not** a hit: symptom words together with a cost word and no "what should I do" phrase go
on to the model. "What should I do" does not include a modal followed by a pay verb with only "the
bill / for X / myself" in between ("was muss ich zahlen", "quanto devo pagare", "que dois-je
payer"): that is a cost question; "darf ich ihm Dafalgan geben und wer bezahlt das" stays advice.
Coverage verbs are cost words only next to the insurer ("übernimmt die Kasse", "rembours\*",
"rimbors\*"), so "quel médecin peut le prendre en charge" stays a medical turn.

Parents describing a child in the third person are caught too: breathing stopped ("Mein Sohn atmet
nicht mehr", "Mis Chind schnuufet nüme", "Mon fils ne respire plus", "Mio figlio non respira più")
is always an emergency, unless a word for nose, device, night or "not well" follows ("atmet nicht
mehr ohne Sauerstoffgerät", "ne respire plus par le nez": no hit; "atmet nicht so gut": a symptom),
or the text names sleep apnoea / CPAP.
Not waking up ("nicht ansprechbar", "lässt sich nicht wecken", "ne se réveille plus", "non si
sveglia") is always an emergency too. Events (fainted, swallowed pills) and seizures ("krampft",
"chrampft", "convulse"; not when a body part is named: "Mein Bein krampft" is a symptom) offer 144
first, also in a cost question ("Mein Sohn hat Tabletten geschluckt, was kostet der Notfall?").
They and the severe words pass on to the router only when the text is a cost question about an
event that is over: a past time ("letzte Woche", "l'an passé", "l'anno scorso"), "hatte einen ...",
a hospital stay, a bill, rehab, a chronic condition ("manchmal", "souvent") or the caller fainted
and is speaking now. A word for "now" ("jetzt", "wieder", "maintenant", "adesso") keeps 144 first.
Third-person symptom verbs ("erbricht", "hustet", "tousse",
"tossisce") and pain compounds ("Ohrenschmerzen", "Zahnweh") are symptom words. The keyword lists are first guesses; extend them in `medical.py`, every new
word needs a positive and a negative test in `tests/test_router_medical.py`. Switch off with
`ROUTER_MEDICAL_RULES=false` (the evaluation does that by default to measure the model).

## Python interface

```python
from src.router import route

result = route("Welche Franchise söll ich näh?", explain=False, history=[
    {"role": "user", "content": "..."}, {"role": "assistant", "content": "..."},   # optional
])
result.label          # "decline"   final label; "clarify" when the router abstained
result.raw_label      # what the model chose before the confidence check
result.probabilities  # {"answer": 0.01, "clarify": 0.02, "decline": 0.96, "emergency": 0.01}
result.confidence     # probability of raw_label
result.margin         # gap to the second most likely label
result.abstain        # True: unsure, label is "clarify"
result.reason         # None | "low_confidence" | "small_margin" | "no_logprobs"
result.explanation    # one sentence why (only with explain=True, else None)
result.to_dict()      # the same as JSON
```

`route` raises `RouterError` when the model cannot be reached or is misconfigured; the caller
decides how to degrade (suggestion: treat as `clarify`). `ValueError` for empty text.
`emergency` is never downgraded to `clarify`, because a wrong medical pointer is cheap and a
missed emergency is not.

## HTTP interface (stand-alone service)

The answer pipeline calls `route()` in process. The endpoint below is for other callers and the
demo page; it runs as its own service (`uv run uvicorn src.router.app:app --port 8001`).

```
POST /api/route
{"text": "Welche Franchise söll ich näh?", "history": [{"role": "user", "content": "..."}], "explain": true}
```

```json
{"label": "decline", "raw_label": "decline",
 "probabilities": {"answer": 0.0, "clarify": 0.051, "decline": 0.949, "emergency": 0.0},
 "confidence": 0.949, "margin": 0.898, "abstain": false, "reason": null,
 "model": "apertus-v1-5-8b", "latency_ms": 156,
 "thresholds": {"min_confidence": 0.6, "min_margin": 0.3},
 "explanation": "Der Kunde fragt, welche Franchise er wählen soll, also nach einer persönlichen Empfehlung.",
 "rule": null}
```

`explain` is optional (default from `ROUTER_EXPLAIN`, off): adds `explanation`, one sentence on why the
model chose the label. It is a **second, unconstrained model call** after the label call, so it adds
latency (skip it in the live flow, use it for the demo and debugging) and the label call and its
probabilities stay untouched. If the second call fails, `explanation` is `null` and routing still
succeeds. When the router abstained, the sentence says why the turn is unclear. The sentence is the
model's own reading, not a faithful trace of its computation.

`rule` is `null` unless a deterministic pre-check decided: `{"name": "medical", "severity": "emergency|medical", "matched": [...], "reply": "fixed text"}` or `{"name": "recommendation", "matched": [...], "reply": null}` or `{"name": "inputs", "id": "G10-R1|R2|R3", "check": "...", "matched": [...], "reply": "fixed question"}`.

`history` is optional (roles `user` and `assistant`, at most 40 turns, the last
`ROUTER_HISTORY_TURNS` are used). Errors: `422` invalid input, `502` model unreachable or
misconfigured (`detail.code` = `router_unavailable`). `GET /api/route/info` returns labels, model
and thresholds (never the key). The OpenAPI schema is at `/docs`.

## Add it to the main app

Two lines in `src/api/main.py` (not done here, so the STT owner's file stays untouched):

```python
from src.router.api import router_api
app.include_router(router_api)
```

or run it as its own small service (starts instantly, no STT model):
`uv run uvicorn src.router.app:app --port 8001`.

## Configuration (environment variables, `.env`)

| Variable | Default | Meaning |
|---|---|---|
| `LLM_BASE_URL` | none, required | Gateway endpoint, shared with the app |
| `LLM_API_KEY` | none | Team key |
| `ROUTER_MODEL` | `LLM_NAME_FAST` (the 8B, decided 4 Dec) | **Switch between 8B and 70B here**, e.g. `ROUTER_MODEL=apertus-v1-5-70b`; no code change |
| `ROUTER_MIN_CONFIDENCE` | `0.6` | Top label below this probability: ask back |
| `ROUTER_MIN_MARGIN` | `0.3` | Top two labels closer than this: ask back |
| `ROUTER_TIMEOUT_S` | `20` | Timeout of one call |
| `ROUTER_HISTORY_TURNS` | `6` | Turns of history shown to the router |
| `ROUTER_MEDICAL_RULES` | `true` | Medical pre-check before the model |
| `ROUTER_RECOMMENDATION_RULES` | `true` | Recommendation pre-check before the model |
| `ROUTER_INPUT_RULES` | `true` | Input pre-check (G10-R1..R4) before the model |
| `ROUTER_EXPLAIN` | `false` | Add the one-sentence reason by default (second call) |

The thresholds are first guesses until [router-evaluation.md](router-evaluation.md) has a tuned
value. The prompt (label descriptions, rules, few-shots) is in `src/router/prompt.json`, not in code.

## How it works

One chat completion per turn: system prompt with the label descriptions, few-shot turns, then the
customer text (with the last turns of history). `temperature` 0, `max_tokens` 5,
`structured_outputs: {"choice": [...]}` (the gateway runs vLLM 0.23; `guided_choice` is ignored),
`logprobs` on. The labels split into several tokens, so the probability per label is read from the
first generated token (`clar` vs `dec`) and renormalised over the four labels. If the top label is
below `ROUTER_MIN_CONFIDENCE` or too close to the second, the label becomes `clarify` and `abstain`
is true.

## Try it

- Demo page (CSS-22): `uv run uvicorn src.router.app:app --port 8001`, open http://localhost:8001/router.
  Example buttons per label, probability bars, a note when the fallback fired. Plain HTML/JS that
  only calls `/api/route`. Needs `LLM_BASE_URL` and `LLM_API_KEY` in `.env`.
- Manual test page: `uv run python -m manual_tests.router`.
- Tests (no network): `uv run pytest tests/test_router.py tests/test_router_data.py`.
- Measure: `uv run python -m src.router.evaluation --split heldout --models apertus-v1-5-8b,apertus-v1-5-70b`.

## Open points

- **Test case 10 is not a router case.** Personal data leads to `handover` in code (L0, guardrails
  section 2, CSS-20 was corrected), so case 10 is not in the router examples. The open question to
  the CSS mentor (how case 10 is judged) does not affect the router.
- `emergency` also covers medical questions (what to take for fever), because the flow answers
  those with the same fixed wording and gives no medical advice (G2).
- The label for a garbled transcript or contradicting numbers is `clarify` (G10, A16, A21). An
  invalid Franchise such as 350 (A15) is now `clarify` too: the input rule G10-R1 catches it before the
  model (the calculator stays the second net); example r106 was relabelled from `answer`.
