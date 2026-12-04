# Input flow: from spoken question to answer

How one customer turn is processed at runtime. This is the flow as built on `main` (`src/answer.py`), with the planned RAG step marked orange; the long form
is arc42 [§6 Runtime view](architecture/06-runtime-view.md), the decisions are
[AD4](architecture/09-architecture-decisions.md). Which parts are must-haves and which extras:
[scope.md](scope.md).

Source of the diagram: [diagrams/06-runtime-flow.mmd](diagrams/06-runtime-flow.mmd) (Mermaid). Components and models
on one page: [diagrams/05-architecture.mmd](diagrams/05-architecture.mmd) (arc42 §5).

**Status (4 Dec):** retrieval is not built yet (CSS-48 to CSS-53). Today the sources for the topic go whole into the
70B prompt (`select_sources()`); the diagram shows RAG as the planned replacement for that box. Runtime models:
Whisper Swiss German (STT), Apertus 8B (router, calculator inputs), Apertus 70B (answer), bge-m3 (planned
embeddings). Nothing else runs at runtime.

**Design principle:** the bot answers, asks a clarifying question, or says plainly that it has no
reliable answer and points to official information. A medical emergency leads to the CSS medical
advice line, doctor and 144. Personal data, a wish for a human and out-of-scope topics get a fixed
referral to customer service (`src/answer.py`, G6, G9, G13); the bot never processes personal data.

```mermaid
flowchart TD
    %% Solid = on main (src/answer.py respond()). Dashed / orange = planned (RAG, CSS-48 to CSS-53).
    U([Caller speaks or types]) --> STT["Speech to text<br/>Whisper Swiss German (open weights)<br/>POST /api/stt"]
    STT --> TXT[Transcript + dialect]
    TXT --> API["POST /api/answer<br/>text, lang, last 5 exchanges"]

    API --> PRE{"Rule pre-checks, no model call<br/>1 medical words<br/>2 personal data<br/>3 staff data / wish for a human<br/>4 prompt injection<br/>5 recommendation request<br/>6 out of scope topic"}
    PRE -- medical / emergency --> MED["Fixed reply: CSS medical advice, doctor, 144"]
    PRE -- personal data, human, out of scope --> REF["Fixed reply: referral to customer service"]
    PRE -- injection --> OFF[Fixed reply: off topic]
    PRE -- recommendation --> DEC[behaviour: no_recommendation]
    PRE -- passes --> R

    R{"Router: Apertus 8B<br/>answer, clarify, decline, emergency<br/>constrained choice, logprob confidence"}
    R -- unsure --> CQ[Fixed clarifying question]
    R -- clarify --> CQ
    R -- emergency --> MED
    R -- decline --> DEC
    R -- answer --> CI

    CI["Calculator inputs: Apertus 8B, JSON<br/>only amounts the caller said"] --> CALC["Python calculator<br/>deductible, co-payment, CHF 700 cap<br/>no LLM arithmetic"]
    CALC -- input missing or wrong --> CQ
    CALC --> SRC
    DEC --> SRC

    SRC["Sources into the prompt<br/>today: whole knowledge base, select_sources()<br/>src/knowledge/ BAG, CSS, law DE/FR/IT"]
    RAGP["PLANNED RAG, CSS-48 to 53<br/>bge-m3 embeddings, vector search,<br/>top passages instead of whole base"]
    RAGP -.-> SRC

    SRC --> AP["Answer: Apertus 70B<br/>caller's dialect, only from sources + calculated values<br/>decline: factors + next step"]
    AP --> GATE{"Certainty gate + 12 post-checks<br/>source cited and retrieved?<br/>numbers = calculator? no recommendation?"}
    GATE -- fail, first time --> AP
    GATE -- fail again --> TPL[Fixed safe template<br/>not sure + pointer to official info]
    GATE -- ok --> OUT

    MED --> OUT
    REF --> OUT
    OFF --> OUT
    CQ --> OUT
    TPL --> OUT
    OUT(["Reply: text + source links + calculation steps<br/>shown in chat widget"])
    OUT -. "browser keeps chat, sends last 5 exchanges, server stores nothing" .-> API

    classDef planned stroke:#d97706,stroke-width:2px,stroke-dasharray:5 5,fill:#fff7ed,color:#7c2d12
    class RAGP planned
```

## Steps

Implemented for text input in `src/answer.py` (`respond()`, HTTP `POST /api/answer`). Retrieval is not
built yet (CSS-48 to CSS-53): the sources for the topic go whole into the prompt (arc42 AD).

1. **Speech to text.** Whisper (Swiss German) returns the transcript and the detected dialect
   ([AD3](architecture/09-architecture-decisions.md)). Text input skips this step.
2. **Rule pre-checks (no model), in this order:** medical words (fixed reply: CSS medical advice,
   doctor, 144), personal data (fixed referral to customer service), staff-data questions and a wish
   for a human (referral), prompt injection (off-topic reply), recommendation request (goes on as
   `no_recommendation`), out-of-scope topic (referral with a summary).
3. **Router (Apertus 8B, one call).** Sorts the turn into `answer`, `clarify`, `decline` or
   `emergency` (safety net behind the medical rule). Constrained output, temperature 0, few-shot
   prompt, confidence from the first-token logprob (see "Router call" below). Unsure or close
   labels lead to a fixed clarifying question, so the bot asks instead of guessing.
4. **Calculator.** For `answer`, Apertus 8B extracts the amounts the caller said as JSON (an amount
   the caller did not say is rejected and leads to a clarifying question). The Python calculator
   computes deductible, co-payment and the CHF 700 cap. The model never calculates.
5. **Sources.** Today: the relevant sources in `src/knowledge/` go whole into the prompt
   (`select_sources()`). **Planned (CSS-48 to CSS-53):** RAG with bge-m3 embeddings finds the best
   passages instead. If no source fits, the bot says it has no reliable answer.
6. **Apertus 70B answers**, in the caller's dialect, only from the sources and the calculated
   values. For `no_recommendation` (e.g. "which deductible?") it gives the factors and a next step.
7. **Certainty gate and post-checks (rules, no model).** The answer must cite a retrieved source, its
   numbers must equal the calculator's values, and it must contain no recommendation (12 checks).
   On failure Apertus regenerates once; if the second answer fails too, a fixed template states the
   uncertainty and points to official information.
8. **Reply** with source links and the calculation steps. A follow-up re-enters at step 1; the
   browser keeps the chat and sends the last 5 exchanges, the server stores nothing (AD8).

## Why this shape

- **Hard rules first, where a model must not decide:** medical, personal data, recommendation, scope.
- **Router once, up front, with the small Apertus.** Faster than a second model call after the
  answer, stays within the runtime rule (only Apertus), and the 70B does the actual work. A low or
  close confidence leads to a question, which fits "show uncertainty, don't guess" (M7).
- **No source, no answer.** An honest "I have no reliable answer" instead of hallucination (hard
  rule 6), with a way forward instead of a dead end.
- **Numbers only from the calculator**, and the output check compares them with Apertus' text.
- **Deterministic output check instead of a second model call.** It can be unit-tested and is easy
  to explain in the report. One regeneration gives a failed answer a second chance before the bot
  falls back to stating its uncertainty.

## Open points

- **Test case 10 and personal data (to confirm with the CSS mentor).** The code refers personal data
  to customer service (G6), as test case 10 expects; earlier versions of this page said customers may
  give personal data. These places should be checked for consistency:
  `data/data_description.md` case 10 expects a handover when an insurance number is mentioned, and
  these places still say so and have not been changed: [eval.md](eval.md) (case 10, V6),
  [scope.md](scope.md) (case 10 row), [domain.md](domain.md) (`handover`),
  [stage-2 spec](stage-2-answer-and-speech.md) (`personal_data_handover`, guardrail G6, A6) and
  hard rule 4 in `AGENTS.md`. Ask the mentor how case 10 is judged; a reply that explains it has
  no access to personal statements and names the customer service channel is a candidate that
  satisfies both readings.
- **Router model.** Laya was considered but is not allowed at runtime, so the router is Apertus 8B
  ([AD4](architecture/09-architecture-decisions.md)). Laya stays a recommendation for the customer in
  the pitch.
- The pointer in emergencies comes from `src/knowledge/css-kontakt-medizinischer-rat.md`; check
  the numbers against the official CSS page.
- Latency of the extra 8B router call and of one possible regeneration is to be measured in the
  evaluation.

## Router call (tested on the gateway, 4 Dec 2026)

Implemented in `src/router/`; usage and integration in [router.md](router.md).

The Keera Gateway runs vLLM 0.23. `apertus-v1-5-8b` accepts constrained output and returns logprobs:

```json
{
  "model": "apertus-v1-5-8b",
  "temperature": 0,
  "max_tokens": 5,
  "structured_outputs": {"choice": ["answer", "clarify", "decline", "emergency"]},
  "logprobs": true,
  "top_logprobs": 5
}
```

- **The parameter is `structured_outputs` with `choice`.** `guided_choice` is ignored on this vLLM
  version.
- **Labels are split into several tokens** (for example `clar` + `ify`), so the confidence is the
  logprob of the **first token**, compared across the first tokens of the four labels. Example:
  `clar` at -0.0015 against `dec` at -12.0 is a clear `clarify`.
- **Zero-shot is not enough.** With only an instruction in the system prompt, "Welche Franchise söll
  ich näh?" came back as `clarify`, but `decline` is expected. The prompt needs few-shot examples
  per label, including dialect phrasings; measure router accuracy on the 10 test cases and extra
  dialect questions in [eval.md](eval.md).
