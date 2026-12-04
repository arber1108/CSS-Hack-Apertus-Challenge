# 6. Runtime View

> Walk through the scenarios that matter, as sequences. The four below are the
> ones the challenge evaluates, so cover at least these; add any scenario where
> the architecture is non-obvious. Sequence diagrams go in `../diagrams/`.

## 6.0 Overview: one customer turn

Flow of every turn as built on `main`, with the planned RAG step in orange. Detail and rationale:
[flow.md](../flow.md). Diagram source: [../diagrams/06-runtime-flow.mmd](../diagrams/06-runtime-flow.mmd).

```mermaid
flowchart TD
    %% Solid = on main (src/answer.py respond()). Dashed / orange = planned (RAG, CSS-48 to CSS-53).
    U([Caller speaks or types]) --> STT["Speech to text<br/>Whisper Swiss German (open weights)<br/>POST /api/stt"]
    STT --> TXT[Transcript + dialect]
    TXT --> API["POST /api/answer<br/>text, lang, last 5 exchanges"]

    API --> PRE{"Rule pre-checks, no model call<br/>1 medical words<br/>2 personal data<br/>3 staff data / wish for a human<br/>4 prompt injection<br/>5 recommendation request<br/>6 out of scope topic"}
    PRE -- medical / emergency --> MED["Fixed reply: CSS medical advice, doctor, 144<br/>+ Kids Line if about a child"]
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
    FC["Fact check: second Apertus call<br/>EVAL ONLY, not live (AD9)"]
    GATE -.-> FC

    MED --> OUT
    REF --> OUT
    OFF --> OUT
    CQ --> OUT
    TPL --> OUT
    OUT(["Reply: text + source links + calculation steps<br/>shown in chat widget"])
    OUT -. "browser keeps chat, sends last 5 exchanges, server stores nothing, logs hold only route, checks, latency (AD10)" .-> API

    classDef planned stroke:#d97706,stroke-width:2px,stroke-dasharray:5 5,fill:#fff7ed,color:#7c2d12
    class RAGP,FC planned
```

The scenarios below are paths through this flow: 6.1 is the `answer` path, 6.2 the `decline` path,
6.3 the `clarify` path, 6.4 the paths without a reliable answer (rare; handover to people only in
medical emergencies).

## 6.1 Sourced answer to a spoken question about the sample bill

> Happy path, end to end: audio in → transcript → retrieval → answer with
> sources → text out. Name the component at each step and say where the
> Franchise / Selbstbehalt figures are computed.

**TODO**

## 6.2 Recommendation request — "Which deductible should I choose?"

> How the system recognises the request as out of scope and still returns
> something useful: the relevant factors and a next step, without a personal
> recommendation. Say which component makes that call.

**TODO**

## 6.3 Ambiguous request — clarifying question

> What counts as ambiguous, how that is detected, and how the clarification is
> fed back into the next turn.

**TODO**

## 6.4 Out-of-scope or unanswerable question — handover

> How "I cannot answer this reliably" is reached rather than guessed past, and
> what the handover to an advisor carries with it.

**TODO**

---

[← 5. Building Block View](05-building-block-view.md) · [Overview](README.md) · [7. Deployment View →](07-deployment-view.md)
