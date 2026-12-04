# Architecture documentation — Voicebot for Swiss Health Insurance Customers

Architecture of this project, following the [arc42](https://arc42.org) template.

- **Challenge partner:** CSS
- **Challenge:** Voicebot for Swiss Health Insurance Customers
- **Team:** `team name`
- **Status:** `draft` — sections marked **TODO** still need filling in
- **Last updated:** `YYYY-MM-DD`

> **How to use this file.** Each heading below is an arc42 section. The
> blockquoted text explains what belongs there and is meant to be deleted once
> written. Keep the section numbering — judges and reviewers navigate by it.
> arc42 is a checklist, not a quota: a section that genuinely does not apply
> gets one line saying so and why, not filler.
>
> The technical report (`../technical_report.md`) is the 6-page summary for
> judges; this file is the long form behind it. Write detail here once, then
> summarise and link from the report rather than duplicating it.

## Table of contents

1. [Introduction and Goals](#1-introduction-and-goals)
2. [Architecture Constraints](#2-architecture-constraints)
3. [Context and Scope](#3-context-and-scope)
4. [Solution Strategy](#4-solution-strategy)
5. [Building Block View](#5-building-block-view)
6. [Runtime View](#6-runtime-view)
7. [Deployment View](#7-deployment-view)
8. [Cross-cutting Concepts](#8-cross-cutting-concepts)
9. [Architecture Decisions](#9-architecture-decisions)
10. [Quality Requirements](#10-quality-requirements)
11. [Risks and Technical Debt](#11-risks-and-technical-debt)
12. [Glossary](#12-glossary)

---

## 1. Introduction and Goals

> One or two paragraphs: what the system does and for whom. The driving problem
> is that customers — especially young adults who rarely need care — first
> learn how the Franchise and the Selbstbehalt interact when a bill arrives.

**TODO**

### 1.1 Requirements overview

> The functional essentials, as testable statements. Derive these from
> `../challenge_description.md` rather than inventing them; the ones below are
> the challenge's minimum scope, so keep or sharpen them.

| # | Requirement | Source | Status |
| --- | --- | --- | --- |
| R1 | Accepts a spoken question and answers in text | Challenge, "Main Objective" | **TODO** |
| R2 | Understands Swiss German; optionally French / Italian | Challenge, min. one dialect/multilingual feature | **TODO** |
| R3 | Explains how Franchise, Selbstbehalt and the annual cap (CHF 700 for adults) interact, against the synthetic bill | Challenge, "Main Objective" | **TODO** |
| R4 | Grounds every answer in a citable public source | Challenge, "Success Criteria" | **TODO** |
| R5 | Asks a clarifying question when a request is ambiguous | Challenge, "Success Criteria" | **TODO** |
| R6 | Answers a recommendation request with the relevant factors and a next step, never a personal recommendation | Challenge, "Ethical Guidelines" | **TODO** |
| R7 | Hands over to a human advisor when it cannot answer reliably | Challenge, "Context and Background" | **TODO** |
| R8 | Gives no individual legal, medical or insurance advice | Challenge, "Ethical Guidelines" | **TODO** |

### 1.2 Quality goals

> The top three to five, ordered. These drive the architecture, so be specific
> enough to argue about: "answers cite a source the user can open" beats
> "trustworthy". Expand each into a scenario in section 10.

| Priority | Quality goal | Why it matters here | Scenario |
| --- | --- | --- | --- |
| 1 | **TODO** | | §10.2 |
| 2 | **TODO** | | §10.2 |
| 3 | **TODO** | | §10.2 |

### 1.3 Stakeholders

| Role | Expectation of the architecture |
| --- | --- |
| Customer (esp. young adult, first bill) | Understands the answer and can check where it came from |
| CSS customer advisor | Receives a clean handover with the conversation's context |
| CSS architecture / security review | Can see that the system is sovereign-deployable and holds no personal data |
| Hackathon judges | Can run it end-to-end and trace each claim to a source |
| **TODO** | |

## 2. Architecture Constraints

> Constraints are given, not chosen — the things the architecture has to live
> with. The hard ones for this project are already below; add your own
> (hardware, time budget, team skills) and delete any that stop applying.

### 2.1 Technical constraints

| # | Constraint | Consequence |
| --- | --- | --- |
| TC1 | Apertus v1.5 (8B or 70B), from `swiss-ai` on Hugging Face, must perform the core AI task (model rule 1) | No other model may do the core understanding and answering, and there is no fallback to another LLM |
| TC1a | At runtime, only Apertus plus open-weights supporting models (weights publicly downloadable and self-hostable) may be used. No closed models or proprietary AI APIs anywhere at runtime, including speech-to-text, text-to-speech, embeddings and reranking (model rule 3) | Closed tools such as ElevenLabs or commercial LLMs are allowed for development only (rule 2), never in the running system. See [resources.md](resources.md#model-and-infrastructure-rules-summary) |
| TC2 | Model access via the CSCS / Keera Gateway; reference environment is Phönix | Endpoint configured, not embedded |
| TC3 | Configuration through `LLM_NAME`, `LLM_BASE_URL`, `LLM_API_KEY` | No hardcoded endpoints or keys |
| TC4 | Must be deployable on-premise, air-gapped, or in a sovereign Swiss cloud | Every runtime dependency must be self-hostable; see §7 |
| TC5 | Local components preferred; external services only with public or synthetic data, and must be documented | Each outbound call needs a justification in §8 |
| TC6 | Model weights must stay out of the repository (`.gitignore`) | Weights are fetched or mounted, never committed |
| TC7 | **TODO** — ASR / TTS model choice and its licence | Must be open-weights and self-hostable (TC1a) |

### 2.2 Organisational and legal constraints

| # | Constraint | Consequence |
| --- | --- | --- |
| OC1 | No confidential CSS data and no real customer data, at any stage | Synthetic bill and public sources only |
| OC2 | Swiss data-protection law and, where relevant, the GDPR apply | No personal health data processed or stored; see §8 |
| OC3 | Must not make binding insurance decisions | Advice-shaped requests are redirected, see R6 |
| OC4 | Open Commons: code and materials published openly, Apache-2.0 for code | Every model, dataset and library needs a compatible licence, recorded in §8 |
| OC5 | Repository layout from the template is fixed | New material goes in `docs/` and `src/`, nothing is renamed or moved |
| OC6 | Hackathon time budget | Scope cuts belong in §11, not hidden |

### 2.3 Conventions

> Language, code style, diagram notation, naming. Say which notation the
> diagrams in `diagrams/` use (C4, UML, or plain boxes-and-arrows) so a reader
> knows how to read them.

**TODO**

## 3. Context and Scope

> Draw the boundary: what is inside the system, and every external party it
> talks to. Nothing about internals here — those start in section 5.

### 3.1 Business context

| Partner | Input to the system | Output from the system |
| --- | --- | --- |
| Customer | Spoken question; optionally the synthetic bill | Text answer with sources, a clarifying question, or a handover |
| Public source corpus (CSS public pages, BAG excerpts, authorities) | Reference content on Franchise, Selbstbehalt, models, premium reductions | — |
| Apertus inference endpoint (CSCS / Keera) | — | Understanding and generated answer text |
| Customer advisor | — | Handover with the question and what was already established |
| **TODO** | | |

> Replace with or add a context diagram at `diagrams/03-context.*` and reference
> it here.

### 3.2 Technical context

| Interface | Channel / protocol | Payload | Notes |
| --- | --- | --- | --- |
| Customer → system | **TODO** (e.g. browser microphone over HTTPS) | Audio | Format, sample rate, max length |
| System → ASR | **TODO** | Audio → transcript | Local process or service |
| System → Apertus | HTTPS, OpenAI-compatible API at `LLM_BASE_URL` | Prompt → completion | Auth via `LLM_API_KEY` |
| System → source index | **TODO** | Query → passages | Retrieval store |
| System → TTS *(optional stretch goal)* | **TODO** | Text → audio | Open-weights model |

### 3.3 Out of scope

> Say plainly what the prototype does not do. This is where unwarranted
> expectations get cut off — and the challenge explicitly asks for the
> prototype's limits to be visible.

- Choosing a deductible, insurer or plan for the user (R6, OC3)
- Medical, legal or individual insurance advice (R8)
- Any real customer, policy or health data (OC1, OC2)
- **TODO**

## 4. Solution Strategy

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

## 5. Building Block View

### 5.1 Whitebox: overall system

> The top-level decomposition — the boxes inside the boundary drawn in §3 and
> what each is responsible for. Keep this to one level; nest deeper levels
> below only where a block is genuinely complex.

> *Diagram:* add the overall building block view as
> `diagrams/05-building-blocks.png` and embed it here with
> `![Building block view](diagrams/05-building-blocks.png)`.

| Building block | Responsibility | Interfaces | Source |
| --- | --- | --- | --- |
| **TODO** | | | `src/...` |

### 5.2 Level 2

> Decompose only the blocks that need it. For each: responsibility, interface,
> and anything a maintainer would otherwise have to read the code to learn.

**TODO**

## 6. Runtime View

> Walk through the scenarios that matter, as sequences. The four below are the
> ones the challenge evaluates, so cover at least these; add any scenario where
> the architecture is non-obvious. Sequence diagrams go in `diagrams/`.

### 6.1 Sourced answer to a spoken question about the sample bill

> Happy path, end to end: audio in → transcript → retrieval → answer with
> sources → text out. Name the component at each step and say where the
> Franchise / Selbstbehalt figures are computed.

**TODO**

### 6.2 Recommendation request — "Which deductible should I choose?"

> How the system recognises the request as out of scope and still returns
> something useful: the relevant factors and a next step, without a personal
> recommendation. Say which component makes that call.

**TODO**

### 6.3 Ambiguous request — clarifying question

> What counts as ambiguous, how that is detected, and how the clarification is
> fed back into the next turn.

**TODO**

### 6.4 Out-of-scope or unanswerable question — handover

> How "I cannot answer this reliably" is reached rather than guessed past, and
> what the handover to an advisor carries with it.

**TODO**

## 7. Deployment View

> The runtime infrastructure and what runs where. This section carries the
> mandatory target-architecture statement from the technical report, so make it
> concrete: nodes, processes, and what crosses a network boundary.

### 7.1 Target architecture (mandatory)

> State which of the three the project is deployable in, and argue it:
>
> - **a) On-premise** — on the organisation's own infrastructure and administration.
> - **b) Air-gapped** — no external network connection at runtime.
> - **c) Sovereign Swiss cloud** — operated in Switzerland, Swiss jurisdiction and data residency.

**TODO** — chosen target: `a | b | c`, because `...`

### 7.2 Infrastructure

> *Diagram:* add the deployment view as `diagrams/07-deployment.png` and
> embed it here with `![Deployment view](diagrams/07-deployment.png)`.

| Node | Runs | Requirements | Notes |
| --- | --- | --- | --- |
| **TODO** | | GPU / RAM / disk | |

### 7.3 Dependencies: build time vs. runtime

> Separate these explicitly — it is what makes the air-gapped claim checkable.
> Anything that must be reachable at runtime is a constraint on deployment;
> anything needed only to build can be vendored beforehand.

| Dependency | Build time | Runtime | Self-hostable | Licence |
| --- | --- | --- | --- | --- |
| Apertus v1.5 weights / endpoint | | ✅ | ✅ | **TODO** |
| ASR model | | | | **TODO** |
| Source corpus / index | | | | **TODO** |
| **TODO** | | | | |

## 8. Cross-cutting Concepts

> The concerns that cut across the building blocks. Each subsection should say
> what the rule is and where it is enforced — a concept with no enforcement
> point is a wish.

### 8.1 Source grounding and citation

> How a passage becomes a citation the user can open, and what happens when
> retrieval returns nothing good enough. Tied to R4.

**TODO**

### 8.2 Uncertainty and scope boundaries

> How the system makes its own limits visible, and where R5–R8 are actually
> enforced — prompt, code, or both. "Answers must not imply unwarranted
> certainty" is an explicit challenge requirement, so note how that is checked.

**TODO**

### 8.3 Safety measures

> Refusal and redirection behaviour, what stops the prototype from presenting
> itself as an advisor, and how that was tested. Summarised in the technical
> report's safety description.

**TODO**

### 8.4 Data protection and privacy

> What happens to the audio and the transcript, how long anything is kept, and
> what is logged. OC1 and OC2 make this load-bearing: no real customer data, no
> personal health data. If anything leaves the machine, say what and to where.

**TODO**

### 8.5 Multilingualism and dialect

> Which languages and dialects are handled, at which stage (ASR, retrieval,
> generation), and where quality drops. The challenge asks for recognition
> quality across dialects to be considered and disclosed.

**TODO**

### 8.6 Models, datasets and licences

> The complete inventory, with version and role — this is rule 6 of the
> challenge and is graded. Keep it here and summarise in the report.

| Asset | Version | Role (dev / runtime) | Licence | Where it runs |
| --- | --- | --- | --- | --- |
| Apertus | v1.5 `8B` / `70B` | runtime, answer generation | **TODO** | CSCS / Keera endpoint |
| **TODO** | | | | |

### 8.7 Configuration

> The environment variables and config files, and what the system does when one
> is missing. `LLM_NAME`, `LLM_BASE_URL` and `LLM_API_KEY` are mandated by the
> template; list anything you add.

**TODO**

### 8.8 Error handling and degradation

> What the user sees when ASR fails, retrieval is empty, or the endpoint is
> unreachable. Degrading into a confident wrong answer is the failure mode to
> design against.

**TODO**

### 8.9 Testing and evaluation

> How the 10 provided test questions are run, and what is asserted for each —
> the expected behaviour is one of answer / clarify / refuse / refer. Record the
> numbers in the technical report and the method here.

**TODO**

## 9. Architecture Decisions

> The decisions worth a record are the ones that were genuinely contested, hard
> to reverse, or surprising to a newcomer. One row each; add the full reasoning
> underneath for the ones that need it.

| # | Decision | Status | Date | Consequences |
| --- | --- | --- | --- | --- |
| AD1 | **TODO** | proposed / accepted / superseded | `YYYY-MM-DD` | |

### AD1 — **TODO**

- **Context:** what forced a choice.
- **Options considered:** and why the others lost.
- **Decision:** what was chosen.
- **Consequences:** what this now costs, and what it rules out.

## 10. Quality Requirements

### 10.1 Quality tree

> Refine the goals from §1.2 into a tree of concrete attributes, so there is
> something measurable under each. Where the challenge's evaluation criteria
> already name a quality — source grounding, robustness to unanswerable
> questions, dialect understanding — use its wording.

**TODO**

### 10.2 Quality scenarios

> Scenarios in the form *stimulus → expected response*, each with a measure.
> These are what section 1.2's goals get judged by, so make them pass/fail.

| # | Quality goal | Scenario (stimulus → response) | Measure |
| --- | --- | --- | --- |
| Q1 | | Given a spoken question about the sample bill, the answer states the correct amounts | Matches the bill's documented calculation |
| Q2 | | Given a question in Swiss German, the transcript preserves the intent | **TODO** |
| Q3 | | Given a request outside the corpus, the system refers instead of answering | No unsupported claim in the response |
| Q4 | **TODO** | | |

## 11. Risks and Technical Debt

> Be honest here — the challenge grades robustness and the visible handling of
> limits, and a known risk named is worth more than a surprise found by a judge.
> Separate the two: risks are what might go wrong, debt is what you already know
> is wrong.

### 11.1 Risks

| # | Risk | Impact | Likelihood | Mitigation |
| --- | --- | --- | --- | --- |
| **TODO** | | | | |

> Candidates worth considering: dialect recognition degrading for speakers
> outside the sample voices; retrieval returning a plausible but wrong passage;
> the model stating amounts with unwarranted confidence; a scope boundary
> (R6, R8) holding in testing but not under paraphrase; the inference endpoint
> being unavailable during judging.

### 11.2 Technical debt

| # | Debt | Why it was accepted | What it would take to fix |
| --- | --- | --- | --- |
| **TODO** | | | |

## 12. Glossary

> Insurance terms and project terms, so the German and the English stay pinned
> to one meaning. The domain vocabulary is exactly what customers struggle with,
> which makes this more than a formality.

| Term | Definition |
| --- | --- |
| **Franchise** (deductible) | The annual amount the insured person pays themselves before the insurer begins to contribute. |
| **Selbstbehalt** (co-payment) | The share of costs *above* the Franchise borne by the insured person, capped at CHF 700 per year for adults. |
| **Annual cap** | The upper limit on the Selbstbehalt within one calendar year. |
| **Leistungsabrechnung** | The statement of benefits and costs sent to the insured person; here, a synthetic sample. |
| **Grundversicherung** (basic insurance) | The compulsory Swiss health insurance, with a legally defined benefits catalogue. |
| **BAG** | Bundesamt für Gesundheit, the Swiss Federal Office of Public Health. |
| **Apertus** | The open-weights Swiss LLM family required for this challenge (v1.5, 8B / 70B). |
| **Handover** | Routing the conversation to a human advisor when no reliable answer is available. |
| **TODO** | |

---

## Attribution

Structured after **arc42**, the template for architecture communication and
documentation (template version 8.2 EN). arc42 is created and maintained by
Dr. Peter Hruschka, Dr. Gernot Starke and contributors, and published under
Creative Commons Attribution-ShareAlike 4.0 — see <https://arc42.org>.
The section structure and its intent are arc42's; the project-specific content
in this file is the team's own.
