# 1. Introduction and Goals

> One or two paragraphs: what the system does and for whom. The driving problem
> is that customers — especially young adults who rarely need care — first
> learn how the Franchise and the Selbstbehalt interact when a bill arrives.

**TODO**

## 1.1 Requirements overview

> The functional essentials, as testable statements. Derive these from
> `../../challenge_description.md` rather than inventing them; the ones
> below are the challenge's minimum scope, so keep or sharpen them.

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

Scope for the hackathon (must-haves M1 to M8, extras, out of scope) and the mapping to the
10 CSS test cases: [scope.md](../scope.md).

## 1.2 Quality goals

> The top three to five, ordered. These drive the architecture, so be specific
> enough to argue about: "answers cite a source the user can open" beats
> "trustworthy". Expand each into a scenario in section 10.

| Priority | Quality goal | Why it matters here | Scenario |
| --- | --- | --- | --- |
| 1 | **TODO** | | §10.2 |
| 2 | **TODO** | | §10.2 |
| 3 | **TODO** | | §10.2 |

## 1.3 Stakeholders

| Role | Expectation of the architecture |
| --- | --- |
| Customer (esp. young adult, first bill) | Understands the answer and can check where it came from |
| CSS customer advisor | Receives a clean handover with the conversation's context |
| CSS architecture / security review | Can see that the system is sovereign-deployable and holds no personal data |
| Hackathon judges | Can run it end-to-end and trace each claim to a source |
| **TODO** | |

---

[Overview](README.md) · [2. Architecture Constraints →](02-architecture-constraints.md)
