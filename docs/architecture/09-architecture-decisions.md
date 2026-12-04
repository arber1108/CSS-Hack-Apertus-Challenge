# 9. Architecture Decisions

> The decisions worth a record are the ones that were genuinely contested, hard
> to reverse, or surprising to a newcomer. One row each; add the full reasoning
> underneath for the ones that need it.

| # | Decision | Status | Date | Consequences |
| --- | --- | --- | --- | --- |
| AD1 | Apertus v1.5 70B is the default model, 8B the fast option; no thinking variants | accepted | 2026-12-04 | Slower answers than 8B alone; both models are run in the evaluation |
| AD2 | **TODO** | proposed / accepted / superseded | `YYYY-MM-DD` | |

## AD1 — 70B as default model, 8B as fast option, no thinking variants

- **Context:** the Keera Gateway offers four Apertus v1.5 models:
  `apertus-v1-5-8b` and `apertus-v1-5-70b`, which support tool calls, and
  `apertus-v1-5-8b-thinking` and `apertus-v1-5-70b-thinking`, which reason
  before answering and do not support tool calls. The bot has to pick one of
  five behaviours reliably, return structured output for the router, and
  answer fast enough for a spoken conversation.
- **Options considered:**
  - *8B only:* fastest, but we expect it to follow instructions and produce
    valid JSON less reliably. Not measured yet.
  - *Thinking variants:* too slow for a voice call and no tool calls. Their
    main benefit would be multi-step reasoning, and our arithmetic is done in
    the Python calculator, not in the model.
- **Decision:** `LLM_NAME=apertus-v1-5-70b` is the default.
  `LLM_NAME_FAST=apertus-v1-5-8b` is the fast option. Both are run over the
  test cases and compared in [eval.md](../eval.md). The thinking variants are
  not used.
- **Consequences:** higher latency per answer on a shared gateway (a single
  greeting from 70B took 4 to 10 seconds on 2026-12-04). The model is a
  configuration value ([§8.7](08-crosscutting-concepts.md#87-configuration)),
  so switching the default to 8B needs no code change if the evaluation or the
  demo calls for it.

## AD2 — **TODO**

- **Context:** what forced a choice.
- **Options considered:** and why the others lost.
- **Decision:** what was chosen.
- **Consequences:** what this now costs, and what it rules out.

---

[← 8. Cross-cutting Concepts](08-crosscutting-concepts.md) · [Overview](README.md) · [10. Quality Requirements →](10-quality-requirements.md)
