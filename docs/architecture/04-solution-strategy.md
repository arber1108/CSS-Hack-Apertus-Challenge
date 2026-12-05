# 4. Solution Strategy

> The short version of the architecture: the handful of decisions that shape
> everything else, each with its reason. A reader should be able to stop after
> this section and still have the gist. Record the contested ones as decisions
> in section 9.

| Decision | Choice | Rationale |
| --- | --- | --- |
| Speech recognition | `gcoli/whisper-large-v3-swiss-german-mit`, local (AD3) | Swiss German coverage, licence, runs locally |
| Grounding approach | Curated public sources in `src/knowledge/` (DE/FR, partly IT), each with URL and retrieval date; a hybrid search (BM25 + bge-m3, `src/retrieval/`) passes the top pieces plus the law and the main page into the prompt, the full context is the fallback (AD11); passages that recommend a deductible are left out and guarded by a test | Answers must be traceable to a source (R4) |
| Answer generation | Apertus v1.5 `8B` / `70B` | TC1 |
| Calculation of bill amounts | Python calculator `src/calculator.py`; Apertus 8B only extracts the inputs, and every amount in an answer must come from the calculator, a cited source or the caller (C-NUM) | Arithmetic must be correct, so the model does not calculate |
| Scope and safety enforcement | Rules in code before and after the model: pre-checks, router, 17 post-checks C-xx with one regeneration, then a fixed safe template (AD4, [guardrails.md](../guardrails.md)) | R5–R8 must hold even when the model drifts |
| Text-to-speech | Qwen3-TTS 0.6B, local, add-on behind `TTS_ENABLED` (AD12) | Optional stretch goal, built |

> On the bill arithmetic: the challenge grades "the calculation for the sample
> bill is correct" as a success criterion. Decide deliberately whether the
> figures come from a deterministic function or from the model, and say so.

---

[← 3. Context and Scope](03-context-and-scope.md) · [Overview](README.md) · [5. Building Block View →](05-building-block-view.md)
