# 6. Runtime View

> Walk through the scenarios that matter, as sequences. The four below are the
> ones the challenge evaluates, so cover at least these; add any scenario where
> the architecture is non-obvious. Sequence diagrams go in `../diagrams/`.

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
