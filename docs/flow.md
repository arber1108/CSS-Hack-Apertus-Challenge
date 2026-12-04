# Input flow: from spoken question to answer

How one customer turn is processed at runtime. This is the proposed target flow; the long form
is arc42 [§6 Runtime view](architecture/06-runtime-view.md), the decisions are
[AD4](architecture/09-architecture-decisions.md). Which parts are must-haves and which extras:
[scope.md](scope.md).

Source of the diagram: [diagrams/06-runtime-flow.mmd](diagrams/06-runtime-flow.mmd) (Mermaid).

```mermaid
flowchart TD
    U([🎙 Customer speaks]) --> STT[Whisper Swiss German<br/>transcript + dialect detection]
    STT --> IG{Input guardrails<br/>deterministic rules}
    IG -- insurance number / personal data --> HO
    IG -- emergency / medical --> MED[Pointer: doctor / 144<br/>no advice]
    IG -- ok --> R{Laya router<br/>answer · clarify · decline · handover}

    R -- clarify --> CQ[Apertus: phrase the clarifying question]
    R -- handover --> HO[Handover to CSS advisor<br/>contact + summary]
    R -- abstain / unsure --> CQ
    R -- answer / decline --> RAG[RAG: find sources<br/>BAG / CSS, DE/FR/IT]

    RAG -- no source --> HO
    RAG --> CALC{Calculation needed?}
    CALC -- yes --> RC[Calculator<br/>deductible / co-payment / max 700]
    CALC -- no --> AP
    RC --> AP[Apertus: answer in the caller's dialect<br/>only from sources + calculated values<br/>decline = factors + next step]

    AP --> OG{Output check<br/>source cited? numbers = calculator?<br/>no recommendation?}
    OG -- fail --> HO
    OG -- ok --> OUT([💬 Answer with sources<br/>+ calculation steps])
    CQ --> OUT
    HO --> OUT
    MED --> OUT
    OUT -. follow-up question + conversation memory .-> STT
```

## Steps

1. **Speech to text.** Whisper (Swiss German) returns the transcript and the detected dialect
   ([AD3](architecture/09-architecture-decisions.md)).
2. **Input guardrails (rules, no model).** An insurance number or other personal data goes
   straight to handover, an emergency or medical question gets a pointer to a doctor / 144 and
   no advice. Covers test case 10 by construction.
3. **Router (Laya, one call).** Sorts the turn into `answer`, `clarify`, `decline` or `handover`.
   If it is unsure (`abstain`), the bot asks instead of guessing.
4. **Retrieval.** For `answer` and `decline`, find passages in `src/knowledge/`. No source found
   means handover, never an unsourced answer.
5. **Calculator.** If the question needs amounts, the Python calculator computes deductible,
   co-payment and the CHF 700 cap. The model never calculates.
6. **Apertus answers**, in the caller's dialect, only from the retrieved sources and the
   calculated values. For `decline` (e.g. "which deductible?") it gives the factors and a next
   step, not a recommendation.
7. **Output check (rules, no model).** The answer must cite a source, its numbers must equal the
   calculator's values, and it must contain no recommendation. If a check fails, the turn goes to
   handover.
8. **Reply** with sources and the calculation steps. A follow-up question re-enters at step 1,
   with conversation memory (extra E3).

## Why this shape

- **Hard rules first.** A regex for the insurance number and keywords for emergencies are more
  reliable than any model.
- **Router once, up front.** Faster than a second model call after Apertus, and Apertus does the
  actual work. `abstain` leads to a question, which fits "show uncertainty, don't guess" (M7).
- **No source, no answer.** Handover instead of hallucination (hard rule 6).
- **Numbers only from the calculator**, and the output check compares them with Apertus' text.
- **Deterministic output check instead of a second model call.** It can be unit-tested and is easy
  to explain in the report.

## Open points

- **Laya** is open-weights (Apache-2.0, weights on Hugging Face, self-hostable) and listed in
  [arc42 §8.6](architecture/08-crosscutting-concepts.md#86-models-datasets-and-licences). Open: the
  mentor must confirm (CSS-20) that a router counts as a supporting task under the runtime rule, and
  which reader model it uses (we prefer Apertus 8B over the default Qwen3.5-0.8B).
- Handover content (contact channel, summary) comes from `src/knowledge/css-kontakt-medizinischer-rat.md`;
  check the numbers against the official CSS page.
- Latency of the extra router call is to be measured in the evaluation.
