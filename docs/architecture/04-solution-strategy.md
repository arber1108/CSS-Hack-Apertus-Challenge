# 4. Solution Strategy

> The short version of the architecture: the handful of decisions that shape
> everything else, each with its reason. A reader should be able to stop after
> this section and still have the gist. Record the contested ones as decisions
> in section 9.

| Decision | Choice | Rationale |
| --- | --- | --- |
| Speech recognition | **TODO** | Swiss German coverage, licence, runs locally |
| Grounding approach | **TODO** (e.g. retrieval over a curated public corpus) | Answers must be traceable to a source (R4) |
| Answer generation | Apertus v1.5 `8B` / `70B` | TC1 |
| Calculation of bill amounts | **TODO** | Arithmetic must be correct, so consider whether the model does it at all |
| Scope and safety enforcement | **TODO** | R5–R8 must hold even when the model drifts |
| Text-to-speech | **TODO** / not implemented | Optional stretch goal |

> On the bill arithmetic: the challenge grades "the calculation for the sample
> bill is correct" as a success criterion. Decide deliberately whether the
> figures come from a deterministic function or from the model, and say so.

---

[← 3. Context and Scope](03-context-and-scope.md) · [Overview](README.md) · [5. Building Block View →](05-building-block-view.md)
