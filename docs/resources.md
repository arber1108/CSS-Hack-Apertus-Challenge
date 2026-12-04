# Resources & Tools

Copied from the Hack Apertus Basel Notion page "Resources & Tools", with notes on how each resource fits the challenge's model rules.

Following the rule in [`README.md`](README.md) ("write a thing once"), this file only holds what is not already elsewhere:

- Model links, environment variables and support contacts: see the [root README](../README.md).
- Architecture constraints derived from the rules (TC1 to TC6): see [arc42 section 2](architecture/02-architecture-constraints.md).
- The model and licence inventory for rule 6: see [arc42 section 8.6](architecture/08-crosscutting-concepts.md#86-models-datasets-and-licences).

Our partners CSCS/Keera, Hugging Face, ElevenLabs and Edit with Ava support the teams with tools and credits.

## Apertus models

Model links are in the [root README](../README.md#-resources--tools). Key facts from the v1.5 model card:

- Input: text, image and audio (audio resampled to 24 kHz, about 40 tokens per second). Output: text only.
- Context length up to 262,144 tokens.
- Tool calling is supported, but not in thinking mode.
- Serving: Transformers or vLLM via the swiss-ai forks (prebuilt image `ghcr.io/swiss-ai/vllm_apertus_1.5_release`).
- Licence: Apache-2.0 (gated repo, Acceptable Use Policy applies).

## Credits and services

### 1) Inference: CSCS via Keera Gateway

CSCS gives all teams API access to Apertus through the Keera Gateway. Details and credentials: sprintd platform, "Perks" tab.

Configure the app with `LLM_NAME`, `LLM_BASE_URL` and `LLM_API_KEY`, as described in the [root README](../README.md#environment).

### 2) Hugging Face

USD 10 in credits for Inference Providers, Inference Endpoints, Jobs, Spaces, compute and storage (subscription fees excluded). Details: sprintd platform, "Perks" tab.

### 3) ElevenLabs

One month free of the Creator tier (normally USD 22/month, 131k credits), available from 4.12.2026.

If you signed up before 26.11.2026, claim it through their Discord bot using the email you registered with on sprintd:

1. Join the Discord server: https://discord.com/invite/VnBvbbcdEC
2. Get access to the `#coupon-codes` channel
3. Click "Start Redemption"
4. Select the event and fill out the form with your registration email
5. The bot sends you a unique coupon code

Video tutorial: https://youtu.be/S143_JtCtV8

> **Rule check:** ElevenLabs is a closed model. Use it only during development (for example to generate extra test audio). It must not be part of the running solution.

### 4) Edit with Ava

Free credits for video creation. Use it for the 2-minute demo video. Access details are on the Edit with Ava info page linked in Notion.

## Supporting materials

- Official Apertus website and documentation: https://www.apertus-ai.org/
- Technical report, v1.5 model family: https://huggingface.co/papers/2610.15542
- Awesome Apertus overview: https://github.com/rnckp/awesome-apertus
- Ask questions about Apertus science and training: https://ask.apertus-ai.org/

### The model

- **Apertus: Democratizing Open and Compliant LLMs.** The primary source: architecture (xIELU activation, AdEMAMix optimizer), the legally compliant training data pipeline, the "Goldfish objective" against verbatim memorisation, and benchmarks for both sizes.
- **Apertus v1 and v1.5 model collections.** The checkpoints: v1 (8B/70B, base and instruct) and v1.5 (multimodal, longer context).
- **Data Transparency repository.** What the model was trained on and how it was filtered. Useful for arguing data provenance in the report.

### Examples and demos

- **Swiss Legal RAG Demo.** A minimal RAG app: Gradio front end, Apertus-8B via the HF Inference API, answering questions over the Swiss Federal Constitution and Data Protection Act in German, French, Italian or English. No GPU, no vector database. A good template for our source lookup.
- **Apertus Translate.** The core team's experiments on translation and multilingual tasks, with human and automatic evaluation. A template for testing capability claims rigorously.
- **Apertus Probe.** Linear probes on Apertus activations that predict when it is about to hallucinate.
- **Case study: in-house translation for the Canton of Ticino.** A fine-tuned Apertus-8B running production translation for a cantonal government.

### Prompt optimisation

- **A Systematic Survey of Automatic Prompt Optimization Techniques.** A framework and taxonomy of the field.

### Fine-tuning and adaptation

- **Apertus fine-tuning recipes.** LoRA and full-parameter scripts for this model: single-GPU 8B runs on a 40 GB card, multi-node configs for 70B.
- **PEFT and TRL libraries.** PEFT for LoRA/DoRA/prefix/prompt tuning, TRL's SFTTrainer for fine-tuning in a few lines.
- **Alignment Handbook.** A tested SFT/DPO recipe template.

## Model and infrastructure rules (summary)

These are the full rules from the Notion page "Model requirements". [arc42 section 2.1](architecture/02-architecture-constraints.md#21-technical-constraints) turns them into constraints; rules 2, 3 (runtime open-weights only) and 6 (development models too) are only stated here.

1. Apertus v1.5 (8B or 70B) must perform the core AI task.
2. Any tools and models may be used during development, including closed models and coding assistants.
3. At runtime, only Apertus plus open-weights supporting models (for example speech-to-text, embeddings, reranking). No closed models or proprietary AI APIs.
4. Open-weights models may be used as automatic judges during evaluation.
5. The solution must be deployable on-premise, air-gapped or in a sovereign Swiss cloud.
6. The technical report lists every model used in development and at runtime, with version and role.

Breaking rule 1, 3, 5 or 6 makes a submission ineligible for awards.

## CSS clarifications on Discord (4 Dec 2026)

Lisa (CSS) answered questions from the teams in the hackathon Discord. Her messages, summarised:

| Time | Statement | What it means for us |
|---|---|---|
| 12:16 | Reminder of the getting started guide: any tools and models during development; at runtime only Apertus plus open-weights supporting models (embeddings, OCR, speech-to-text, reranking). No closed models or proprietary AI APIs at runtime. | Same as rules 2 and 3 above. |
| 12:18 | The workshop slides are in the challenge template repo (HackApertus/basel-css, `data/`). | Evaluation criteria V1–V6 are in [eval.md](eval.md). |
| 12:34 | The voicebot does **not** have to talk back: answering voice questions **in text** is the challenge. | Text answers are enough. Speech output is a stretch goal. |
| 12:34 | "This must be Apertus, no other open-source models allowed for your solution." | Resolved: open-weights supporting models such as Whisper stay allowed (rule 3), see decisions below. |
| 12:34 | If Apertus manages to talk back **in the dialect of the customer**, that is "Max Pro". Check the technical possibility. | Bonus, not required. Apertus produces text only; check what is possible. |
| 12:34 | ElevenLabs may be used to generate more **synthetic voice examples** for testing. | Development only, listed in arc42 §8.6. |
| 12:34 | Using ElevenLabs so that the bot talks back is **not the sovereign solution** CSS wants. If we do, the pitch needs a recommendation how CSS could approach this sovereignly. | No ElevenLabs at runtime in our solution; if we show it, say how CSS would replace it. |
| 12:34 | Customer perspective: "talking the customer language". Someone speaking Valais German should get an answer in Valais German; an answer in Bernese German is less nice, and standard German should be avoided. | Goal for the answer language: the caller's own dialect. |

### Decisions after the clarifications (4 Dec 2026)

1. **Speech-to-text:** open-weights speech-to-text such as Whisper **is allowed** as a supporting model
   (getting started guide, rule 3). Apertus remains the model for the core task.
2. **Answer language:** we do what CSS asks: the bot answers **in the caller's dialect**, also in the
   written text answer. Standard German only as a fallback when the dialect is not recognised.
