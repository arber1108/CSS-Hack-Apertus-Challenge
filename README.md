# Hack Apertus Basel — Challenge Partner: CSS

[![CI](https://github.com/arber1108/CSS-Hack-Apertus-Challenge/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/arber1108/CSS-Hack-Apertus-Challenge/actions/workflows/ci.yml)

**Team: RemontadAI**

Template repository for [Hack Apertus](https://hackapertus.ch/) submissions.
Every project keeps the same layout, so organizers and judges find the same
things in the same place.

Submissions must use the v1.5 Apertus model family.
The submission must comply with the [HackApertus T&C](https://hackapertus.ch/terms-and-conditions) and the [model and challenge requirements](https://hackapertus.notion.site/basel-challenges-model-requirements)

## 🎯 The Challenge

Voicebot for Swiss Health Insurance Customers

The voicebot that helps customers understand the Swiss health insurance system, with sources and clarifying questions.

## 🔧 Resources & Tools

Check our resources & tools page for detailed information:
[Resources & Tools](https://hackapertus.notion.site/basel-resources-tools)

| Models           | URL                                      |
|------------------|------------------------------------------|
| Apertus v1.5 8B  | [huggingface.co/swiss-ai/Apertus-v1.5-8B](https://huggingface.co/swiss-ai/Apertus-v1.5-8B)  |
| Apertus v1.5 70B | [huggingface.co/swiss-ai/Apertus-v1.5-70B](https://huggingface.co/swiss-ai/Apertus-v1.5-70B) |

## The structure

Keep the files and directories as shown below — don't rename or move them.

| Path | What it is |
| --- | --- |
| `README.md` | The submission requirements |
| `technical_report.md` | The deeper write-up: architecture, evaluation, limitations |
| `challenge_description.md` | Complete Challenge description incl. deliverables 
| `LICENSE` | Apache-2.0 |
| `src/` | Your code |

Project docs: [docs/README.md](docs/README.md) (index), [docs/scope.md](docs/scope.md) (what we build), [docs/guardrails.md](docs/guardrails.md) (rules G1 to G15), [docs/security.md](docs/security.md) (allowlist, threat model, residual risks), [docs/eval.md](docs/eval.md) (results) and [docs/architecture/](docs/architecture/README.md) (arc42), at a glance: [six diagrams](docs/architecture/overview.md).

## Environment

- Include instructions for running the project in your technical report.
- Use the following environment variables:
```
LLM_NAME — name and version of the model
LLM_BASE_URL — endpoint base URL
LLM_API_KEY — your API key
```

## 📦 Submission Requirements & Deliverables

The submission must:
1. follow the template repo and include all prerequisite files and definitions
2. run end-to-end when judges try to run it

### Git repo (URL)
- Create your repo from this template (**Use this template**).
- Keep the layout as it is: don't rename or move its files.
- Set the repo to PUBLIC (Settings --> Collaborators --> Manage Visibility)
- Submit the URL of YOUR Git repo.

### Technical Report (pdf)
- Update [technical_report.md](technical_report.md) in this repository with all the details for your submission.
- Upload a pdf of your technical report to the root of the repo, named as `RemontadAI_Report.pdf`.
- Format: pdf, max. 6 pages w/o references
- Submit the pdf of the technical report.

### Demo video (URL)
- Max. 2 min demo video of your prototype
- Add the link to the **Demo** field at the top of [technical_report.md](technical_report.md)
- Submit the URL of the video.

### Pitch deck (pdf)
- Max. 10 slides

## Getting started

1. Click **Use this template** to create your own repository.

### Run the backend (chat widget, speech to text, answers)

Needs [uv](https://docs.astral.sh/uv/) and ffmpeg (uv installs Python 3.12 itself if missing):

- macOS: `brew install uv ffmpeg`
- Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh` and `sudo apt install ffmpeg`
- Windows: `winget install astral-sh.uv Gyan.FFmpeg`

Then, from the repo root:

```bash
uv run python -m src.start
```

This is the official start: it builds the widget if needed (Node.js), builds the search index if it is missing (downloads bge-m3, ~2.3 GB, once), starts the server and opens http://localhost:8000/widget/. Options: `--port`, `--no-browser`, `--rebuild`. `uv sync` installs the hybrid search (`search` group) by default. Plain server without the extras: `uv run uvicorn src.api.main:app --port 8000`.

Open http://localhost:8000: it redirects to the chat widget at `/widget/` (needs the built `frontend/`, which `src.start` builds; the widget has no audio file upload). Without a build, `/` shows the plain record page, which is also at `/record` (click to record, or upload an audio file).
`GET /health` shows the active speech and voice model, `POST /api/stt` returns the transcript JSON. The answers need `LLM_*` in `.env` (`POST /api/answer`, `POST /api/answer/stream`; spoken answers `POST /api/tts`; see `AGENTS.md` "Stack and commands"). Answer fields, including the `chart` schema: `docs/stage-2-answer-and-speech.md` §6 and §6.1.

- The speech model downloads into the Hugging Face cache on the first start, and the server
  is ready once it is loaded. Which copy depends on the laptop:
  - Apple Silicon: `gcoli/whisper-large-v3-swiss-german-mit-mlx-q8` (1.6 GB)
  - Intel Mac, Windows, Linux: `ct2/` folder of `gcoli/whisper-large-v3-swiss-german-mit` (3.1 GB)
- If the download stalls (it did on the hackathon wifi), fetch the files with curl and point
  `STT_MODEL` at the folder:

  ```bash
  mkdir -p ~/models/whisper-sg-mit-mlx-q8 && cd ~/models/whisper-sg-mit-mlx-q8
  for f in config.json weights.safetensors; do
    curl -LO https://huggingface.co/gcoli/whisper-large-v3-swiss-german-mit-mlx-q8/resolve/main/$f
  done
  cd -
  echo "STT_MODEL=~/models/whisper-sg-mit-mlx-q8" >> .env
  uv run uvicorn src.api.main:app --port 8000
  ```

  `.env` is git-ignored; the backend reads it on start (see `.env.example`).

  On other laptops the same with `gcoli/whisper-large-v3-swiss-german-mit` and the files
  `ct2/config.json ct2/model.bin ct2/preprocessor_config.json ct2/tokenizer.json ct2/vocabulary.json`
  into `~/models/whisper-sg-mit/ct2/`, then `STT_MODEL=~/models/whisper-sg-mit` in `.env`.
  All settings: `src/stt/config.py`.
- Apple Silicon runs it on the GPU with MLX (about 2 s per question). Other machines use
  faster-whisper; on CPU that takes about 15 s, so use an NVIDIA GPU for live use.
- Docker: see [Run with Docker](#run-with-docker) (CPU or NVIDIA GPU; Docker on macOS cannot
  use the Apple GPU, so run natively there).
- Tests: `uv run pytest`; on the 10 test audios: `uv run pytest -m model -s`. CI runs
  `uv run pytest` on every push to `main` and every pull request (`.github/workflows/ci.yml`).

### Answer with retrieval (RAG, default)

The answer step passes only the matching pieces of `src/knowledge/` to Apertus (hybrid search
BM25 + bge-m3, arc42 AD11). Natively this needs two things once per machine:

```bash
uv run python -m src.retrieval build     # builds .search_index/ (downloads bge-m3, ~2.3 GB, once); `src.start` does this itself
uv run python -m src.start
```

- The `search` group is a default group, so plain `uv run` has it (CI uses `--no-group search`). Without it, or without a built index, the bot does not
  fail: it logs `hybrid search unavailable, using the full context` and sends the whole knowledge base
  (slower, 63/80 instead of 71/80 in `docs/eval.md`). The log line `hybrid search ready` confirms it is on.
- Rebuild the index after every change in `src/knowledge/` (same `build` command).
- `RETRIEVAL=off` in `.env` switches back to the full context on purpose.
- `uv run --group search python -m src.context_check` checks that an expected source of each text-set case
  reaches the answer prompt (search hits plus the main page that always goes in whole, CSS-104).
- The 8B calculator extractor (about 2 s) is skipped when the caller said no amount, no number word and
  did not ask about paying (CSS-60, CSS-99). **Default: on** (since the streaming change, CSS-95);
  `ANSWER_SKIP_EXTRACTOR=0` turns it off. Keep it on only if the A/B run in `docs/eval.md`
  ("Extractor skip A/B") shows T1–T10 at 10/10 and no drop on the text set.
- The Docker image downloads bge-m3 and builds the index itself; nothing to do there.

### Run with Docker

The image holds the backend and the STT weights (~3 GB, baked in, no internet needed at
runtime). It is the portable build; the live demo runs natively on a Mac with MLX.

```bash
docker compose up --build
```

Then open http://localhost:8000. `compose.yaml` reads `LLM_*` from `.env` (optional for the
STT-only backend) and publishes the port on `127.0.0.1` only.

Without a local build, pull the image that CI publishes for every commit on `main`:

```bash
docker pull ghcr.io/arber1108/css-hack-apertus-challenge:latest
```

```bash
docker run --rm -p 127.0.0.1:8000:8000 ghcr.io/arber1108/css-hack-apertus-challenge:latest
```

Add `--env-file .env -e STT_MODEL=/models/stt` to pass the `LLM_*` values (the `-e` keeps a
Mac `STT_MODEL` from `.env` out of the container). Each commit on `main` is also tagged with its
full SHA.

### Add a knowledge source

The bot answers only from the Markdown files in `src/knowledge/`, each with its source URL.
To add a page (one line `id lang url topic` in `scripts/knowledge_urls.txt`):

```bash
# 1. Optional: preview what a URL gives (opens a page in the browser, saves nothing)
uv run --with httpx --with trafilatura --with pypdf python -m manual_tests.knowledge_sources

# 2. Add the line to scripts/knowledge_urls.txt, for example:
#    bag-wahlfranchisen-fr  fr  https://www.bag.admin.ch/fr/...  Franchises à option (Frage 7)

# 3. Fetch only the new sources
uv run scripts/build_knowledge.py --new

# Other options: one source again, or all sources (refreshes retrieved_at)
uv run scripts/build_knowledge.py --only bag-wahlfranchisen
uv run scripts/build_knowledge.py
```

It writes `src/knowledge/<id>.md` in the same format as the existing files and updates
`index.json`. Files cleaned by hand are never overwritten. Check the new file, then commit it.

## License

Code: Apache-2.0 (see [LICENSE](LICENSE)). Third-party models, fonts, dependencies and the sources of the knowledge base are listed in [NOTICE](NOTICE); the legal check with risk notes is in [docs/legal-check.md](docs/legal-check.md). This is a hackathon prototype, not an official CSS product.

All Hack Apertus projects are open-sourced. Please check our Terms & Conditions for specific licensing details (6. What you build is open source): https://hackapertus.ch/terms-and-conditions

## Support

### FAQ
💡 https://hackapertus.ch/faq

### Contact

💬 In case you have questions, join the conversation on Discord. Alternatively, send an email to “hello@hackapertus.ch”.
