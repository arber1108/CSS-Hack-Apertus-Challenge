# 2. Architecture Constraints

> Constraints are given, not chosen — the things the architecture has to live
> with. The hard ones for this project are already below; add your own
> (hardware, time budget, team skills) and delete any that stop applying.

## 2.1 Technical constraints

| # | Constraint | Consequence |
| --- | --- | --- |
| TC1 | Apertus v1.5 (8B or 70B), from `swiss-ai` on Hugging Face, must perform the core AI task (model rule 1) | No other model may do the core understanding and answering, and there is no fallback to another LLM |
| TC1a | At runtime, only Apertus plus open-weights supporting models (weights publicly downloadable and self-hostable) may be used. No closed models or proprietary AI APIs anywhere at runtime, including speech-to-text, text-to-speech, embeddings and reranking (model rule 3) | Closed tools such as ElevenLabs or commercial LLMs are allowed for development only (rule 2), never in the running system. See [resources.md](../resources.md#model-and-infrastructure-rules-summary) |
| TC2 | Model access via the CSCS / Keera Gateway; reference environment is Phönix | Endpoint configured, not embedded |
| TC3 | Configuration through `LLM_NAME`, `LLM_BASE_URL`, `LLM_API_KEY` | No hardcoded endpoints or keys |
| TC4 | Must be deployable on-premise, air-gapped, or in a sovereign Swiss cloud | Every runtime dependency must be self-hostable; see §7 |
| TC5 | Local components preferred; external services only with public or synthetic data, and must be documented | Each outbound call needs a justification in §8 |
| TC6 | Model weights must stay out of the repository (`.gitignore`) | Weights are fetched or mounted, never committed |
| TC7 | Speech models are open weights: ASR `gcoli/whisper-large-v3-swiss-german-mit` (MIT, AD3), TTS `Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice` (Apache-2.0, AD12) | Self-hostable and baked into the image (TC1a); no dialect voice, because the only open Swiss German TTS is non-commercial (AD12) |

## 2.2 Organisational and legal constraints

| # | Constraint | Consequence |
| --- | --- | --- |
| OC1 | No confidential CSS data and no real customer data, at any stage | Synthetic bill and public sources only |
| OC2 | Swiss data-protection law and, where relevant, the GDPR apply | No personal health data processed or stored; see §8 |
| OC3 | Must not make binding insurance decisions | Advice-shaped requests are redirected, see R6 |
| OC4 | Open Commons: code and materials published openly, Apache-2.0 for code | Every model, dataset and library needs a compatible licence, recorded in §8 |
| OC5 | Repository layout from the template is fixed | New material goes in `docs/` and `src/`, nothing is renamed or moved |
| OC6 | Hackathon time budget | Scope cuts belong in §11, not hidden |

## 2.3 Conventions

- **Language:** code, comments and docs in English; the team talks German. Fixed bot replies are DE / FR / IT / EN.
- **Commits:** Conventional Commits, trunk-based on `main` (`AGENTS.md`, "Git workflow").
- **Diagrams:** plain boxes and arrows in Mermaid, as text in the Markdown (`overview.md`, `§6.0`, `flow.md`; source `../diagrams/06-runtime-flow.mmd`). No C4 or UML.
- **Naming:** rules G1 to G15, post-checks C-xx, decisions AD1 to AD23, Linear issues CSS-n; source IDs are the file names in `src/knowledge/`.

---

[← 1. Introduction and Goals](01-introduction-and-goals.md) · [Overview](README.md) · [3. Context and Scope →](03-context-and-scope.md)
