# Architecture documentation — Voicebot for Swiss Health Insurance Customers

Architecture of this project, following the [arc42](https://arc42.org) template.

- **Challenge partner:** CSS
- **Challenge:** Voicebot for Swiss Health Insurance Customers
- **Team:** RemontadAI
- **Status:** `draft` — brought up to date with `main` on 2026-12-05; the remaining **TODO**s are facts nobody has measured or named yet (GPU sizing, tool versions)
- **Last updated:** 2026-12-05

> **How to use these files.** One file per arc42 section, listed below. The
> blockquoted text in each explains what belongs there and is meant to be
> deleted once written. Keep the section numbering — judges and reviewers
> navigate by it. arc42 is a checklist, not a quota: a section that
> genuinely does not apply gets one line saying so and why, not filler.
>
> The technical report (`../../technical_report.md`) is the 6-page summary for
> judges; these files are the long form behind it. Write detail here once,
> then summarise and link from the report rather than duplicating it.
>
> `build.sh` concatenates all twelve into one document, for PDF export.

**Start here:** [Architecture at a glance](overview.md), six diagrams on one page.

## Sections

| # | Section | What belongs there |
| --- | --- | --- |
| 1 | [Introduction and Goals](01-introduction-and-goals.md) | What the system does, for whom, its quality goals and stakeholders |
| 2 | [Architecture Constraints](02-architecture-constraints.md) | The technical, legal and organisational constraints it must live with |
| 3 | [Context and Scope](03-context-and-scope.md) | The system boundary: external partners and interfaces |
| 4 | [Solution Strategy](04-solution-strategy.md) | The few decisions that shape everything else |
| 5 | [Building Block View](05-building-block-view.md) | Static decomposition — the boxes inside the boundary |
| 6 | [Runtime View](06-runtime-view.md) | The scenarios that matter, as sequences |
| 7 | [Deployment View](07-deployment-view.md) | Infrastructure, and the mandatory target-architecture statement |
| 8 | [Cross-cutting Concepts](08-crosscutting-concepts.md) | Concerns cutting across the blocks: grounding, safety, privacy, licences |
| 9 | [Architecture Decisions](09-architecture-decisions.md) | The contested or hard-to-reverse decisions, with reasons |
| 10 | [Quality Requirements](10-quality-requirements.md) | Quality goals refined into measurable scenarios |
| 11 | [Risks and Technical Debt](11-risks-and-technical-debt.md) | What might go wrong, and what is already wrong |
| 12 | [Glossary](12-glossary.md) | Insurance and project vocabulary, pinned to one meaning |

---

## Attribution

Structured after **arc42**, the template for architecture communication and
documentation (template version 8.2 EN). arc42 is created and maintained by
Dr. Peter Hruschka, Dr. Gernot Starke and contributors, and published under
Creative Commons Attribution-ShareAlike 4.0 — see <https://arc42.org>.
The section structure and its intent are arc42's; the project-specific content
in these files is the team's own.
