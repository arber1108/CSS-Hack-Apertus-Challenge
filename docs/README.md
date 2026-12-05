# docs/

Architecture documentation for this submission.

| Path | What it is |
| --- | --- |
| `architecture/` | The architecture, in the [arc42](https://arc42.org) structure: one file per section, with [`architecture/README.md`](architecture/README.md) as the index. The long form behind the technical report. |
| `architecture/build.sh` | Concatenates the sections into one document, for PDF export. |
| `diagrams/` | Diagram images and sources, referenced from the arc42 sections. |
| `scope.md` | Agreed scope: CSS rules, must-haves mapped to the 10 test cases, extras, out of scope, pitch note on sovereign speech output. |
| `features.md` | Feature overview for the pitch (German): everything built, grouped by benefit, with evidence, challenge check, demo moments and honest limits. |
| `flow.md` | Input flow of one customer turn (diagram + rationale): guardrails, router, retrieval, calculator, output check. |
| `setup-inference.md` | Step-by-step setup of inference access (Keera Gateway, `.env`, hello-world test, troubleshooting). Start here after cloning. |
| `resources.md` | Hackathon resources and credits (CSCS/Keera, Hugging Face, ElevenLabs, Edit with Ava), Apertus v1.5 facts and the model rules. |
| `stage-1-speech-to-text.md` | Spec for the speech-to-text stage: flow, output JSON, model options, privacy, acceptance criteria. |
| `guardrails.md` | All rules every answer must follow (G1 to G15): enforcement, checks, wording, test cases. |
| `security.md` | Security: output allowlist, never list, threat model with controls and tests, residual risks, red-team run (CSS-124, CSS-131). |
| `design-standards.md` | Design standards for every UI change: `--vb-*` tokens, font, components, accessibility (CSS-72). |
| `domain.md` | Domain rules with sources, behaviours, handover channels, DE/FR/IT terms. |
| `router.md`, `router-evaluation.md` | The router module (interface, config) and its measurements. |
| `eval.md` | The 10 CSS test cases, required content and the results table per run. |
| `performance.md` | Time per stage (STT, router, search, 70B, checks, TTS), start, memory, CPU, widget size; top 3 bottlenecks and numbers for scaling (CSS-79). |
| `test-packages.md` | Pass/fail per case of the quality test packages (CSS-125 to CSS-130). |
| `knowledge-sources.md`, `source-verification.md` | Source catalogue of the knowledge base and the fact check of its key statements (German). |
| `file-upload.md` | The synthetic sample bill PDF demo (CSS-57). |
| `stt/`, `tts/`, `scalability/` | Measurement results: speech to text, spoken answers, load test. |
| `stage-2-answer-and-speech.md` | Spec for routing, answer generation, calculator and optional text to speech; guardrails live in `guardrails.md`. |
| `personas.md` | The two personas (Lea, Marc): background, dialect, situation, goal, prior knowledge, pain points. |
| `edge-case-eval.md`, `eval-css151-edge-cases.md` | Edge-case evaluation (275 synthetic cases, pass rate and latency per category) and the expert check of the CSS-151 edge cases (German). |
| `voice-tests.md` | What the tests for voice in, text out cover (CSS-80). |
| `pipeline-live.md` | The pipeline live view at `/pipeline` (AD25): how to start it and what it shows. |
| `data-protection.md` | Swiss data protection law on storing conversations (CSS-18). |
| `legal-check.md` | Legal check of the repository before the freeze (CSS-74). |
| `pitch-script.md` | Pitch script with live demo (German). |
| `report-details.md` | The longer report tables (building blocks, dependencies, eval results, limitations) the report links to. |
| `ideal-dialogue.md` | Script of the ideal customer-bot conversation for the main scenario, mapped to the 10 test cases. Template for the prompt, the tests and the demo video. |

## How this relates to the technical report

`../technical_report.md` is the submitted write-up and is capped at six pages,
so it stays a summary. The detail lives here, and the report links to it.
The challenge description recommends arc42 for the architecture documentation.
The longer report tables (building blocks, dependencies, all eval results, limitations) are in
`report-details.md`. Rebuild the PDF after every report change:
`uv run --no-project --with markdown --with weasyprint python scripts/build_report_pdf.py`
(macOS needs `brew install pango`; it prints the page count).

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
