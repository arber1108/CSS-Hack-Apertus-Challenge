# docs/

Architecture documentation for this submission.

| Path | What it is |
| --- | --- |
| `architecture/` | The architecture, in the [arc42](https://arc42.org) structure: one file per section, with [`architecture/README.md`](architecture/README.md) as the index. The long form behind the technical report. |
| `architecture/build.sh` | Concatenates the sections into one document, for PDF export. |
| `diagrams/` | Diagram images and sources, referenced from the arc42 sections. |
| `scope.md` | Agreed scope: CSS rules, must-haves mapped to the 10 test cases, extras, out of scope, pitch note on sovereign speech output. |
| `flow.md` | Input flow of one customer turn (diagram + rationale): guardrails, router, retrieval, calculator, output check. |
| `setup-inference.md` | Step-by-step setup of inference access (Keera Gateway, `.env`, hello-world test, troubleshooting). Start here after cloning. |
| `resources.md` | Hackathon resources and credits (CSCS/Keera, Hugging Face, ElevenLabs, Edit with Ava), Apertus v1.5 facts and the model rules. |
| `stage-1-speech-to-text.md` | Spec for the speech-to-text stage: flow, output JSON, model options, privacy, acceptance criteria. |
| `guardrails.md` | All rules every answer must follow (G1 to G14): enforcement, checks, wording, test cases. |
| `stage-2-answer-and-speech.md` | Spec for routing, answer generation, calculator and optional text to speech; guardrails live in `guardrails.md`. |
| `personas.md` | The two personas (Lea, Marc): background, dialect, situation, goal, prior knowledge, pain points. |
| `ideal-dialogue.md` | Script of the ideal customer-bot conversation for the main scenario, mapped to the 10 test cases. Template for the prompt, the tests and the demo video. |
| `pitch-chart-scenarios.md` | Demo questions for the pitch that always show a chart (curve or bar), what breaks the chart, and the test that guards them. |

## How this relates to the technical report

`../technical_report.md` is the submitted write-up and is capped at six pages,
so it stays a summary. The detail lives here, and the report links to it.
The challenge description recommends arc42 for the architecture documentation.

Write a thing once. If it is in the report, link to the section here rather than
restating it.

## Diagrams

Keep the editable source next to the exported image, so a diagram can still be
changed after the hackathon:

```
diagrams/05-building-blocks.png      <- referenced from the document
diagrams/05-building-blocks.excalidraw   <- or .drawio, .puml, .mmd
```

Name files after the arc42 section they belong to (`05-`, `07-`, ...), and state
in section 2.3 of the document which notation they use.
