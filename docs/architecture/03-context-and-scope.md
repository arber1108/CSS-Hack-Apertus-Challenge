# 3. Context and Scope

> Draw the boundary: what is inside the system, and every external party it
> talks to. Nothing about internals here — those start in section 5.

## 3.1 Business context

| Partner | Input to the system | Output from the system |
| --- | --- | --- |
| Customer | Spoken question; optionally the synthetic bill | Text answer with sources, a clarifying question, or a handover |
| Public source corpus (CSS public pages, BAG excerpts, authorities) | Reference content on Franchise, Selbstbehalt, models, premium reductions | — |
| Apertus inference endpoint (CSCS / Keera) | — | Understanding and generated answer text |
| Customer advisor | — | Handover with the question and what was already established |
| **TODO** | | |

> Replace with or add a context diagram at `../diagrams/03-context.*` and
> reference it here.

## 3.2 Technical context

| Interface | Channel / protocol | Payload | Notes |
| --- | --- | --- | --- |
| Customer → system | **TODO** (e.g. browser microphone over HTTPS) | Audio | Format, sample rate, max length |
| System → ASR | **TODO** | Audio → transcript | Local process or service |
| System → Apertus | HTTPS, OpenAI-compatible API at `LLM_BASE_URL` | Prompt → completion | Auth via `LLM_API_KEY` |
| System → source index | **TODO** | Query → passages | Retrieval store |
| System → TTS *(optional stretch goal)* | **TODO** | Text → audio | Open-weights model |

## 3.3 Out of scope

> Say plainly what the prototype does not do. This is where unwarranted
> expectations get cut off — and the challenge explicitly asks for the
> prototype's limits to be visible.

- Choosing a deductible, insurer or plan for the user (R6, OC3)
- Medical, legal or individual insurance advice (R8)
- Any real customer, policy or health data (OC1, OC2)
- **TODO**

---

[← 2. Architecture Constraints](02-architecture-constraints.md) · [Overview](README.md) · [4. Solution Strategy →](04-solution-strategy.md)
