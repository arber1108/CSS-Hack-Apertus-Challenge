# 6. Runtime View

> Walk through the scenarios that matter, as sequences. The four below are the
> ones the challenge evaluates, so cover at least these; add any scenario where
> the architecture is non-obvious. Sequence diagrams go in `../diagrams/`.

## 6.0 Overview: one customer turn

Target flow for every turn, with the guardrails, the router, retrieval, calculator and output
check. Detail and rationale: [flow.md](../flow.md). Diagram source:
[../diagrams/06-runtime-flow.mmd](../diagrams/06-runtime-flow.mmd).

```mermaid
flowchart LR
    A[Whisper] --> B{Input guardrails}
    B --> C{Apertus 8B router}
    C --> D[RAG + calculator]
    D --> E[Apertus]
    E --> F{Output check}
    F --> G([Answer with sources])
    B -. medical emergency .-> H([Pointer: medical advice / 144])
    C -. clarify .-> Q([Clarifying question])
    C -. emergency .-> H
    D -. no source .-> U([No reliable answer + pointer])
    F -. fails twice .-> U
```

The scenarios below are paths through this flow: 6.1 is the `answer` path, 6.2 the `decline` path,
6.3 the `clarify` path, 6.4 the paths without a reliable answer (rare; handover to people only in
medical emergencies).

## 6.1 Sourced answer to a spoken question about the sample bill

> Happy path, end to end: audio in → transcript → retrieval → answer with
> sources → text out. Name the component at each step and say where the
> Franchise / Selbstbehalt figures are computed.

**TODO**

### Synthetic PDF path (CSS-57)

The caller selects one of the two synthetic PDFs and asks a question, or
uses the default question to explain and recalculate it. The widget sends bounded
JSON to `/api/bill/answer`. The server checks the synthetic header and expected
layout, extracts text with `pypdf` in memory and reads only labelled totals. The
calculator converts the annual totals after this bill to the balances before it,
recalculates the split and checks the printed totals. Apertus routes the safe
numeric question and writes the answer from the calculator result, law source and
numeric sample source. The usual output checks and source display apply. An unknown
PDF is rejected before parsing or any model call; no PDF text or question is logged.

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
