# 9. Architecture Decisions

> The decisions worth a record are the ones that were genuinely contested, hard
> to reverse, or surprising to a newcomer. One row each; add the full reasoning
> underneath for the ones that need it.

| # | Decision | Status | Date | Consequences |
| --- | --- | --- | --- | --- |
| AD1 | Speech to text with `gcoli/whisper-large-v3-swiss-german-mit`, faster-whisper in the container, MLX on Mac | accepted | `2026-12-04` | Same weights everywhere; number words need parsing; gsw and de not told apart |
| AD2 | **TODO** | proposed / accepted / superseded | `YYYY-MM-DD` | |

## AD1 — Speech-to-text model and runtime

- **Context:** the bot must understand spoken Swiss German (plus FR) with open-weights,
  self-hosted models only. Options are listed in `docs/stage-1-speech-to-text.md` section 4.
- **Options considered:** Apertus native audio (gateway support unclear), plain Whisper
  large-v3 (loses dialect), Swiss German Whisper fine-tunes (CSS-7 ranking). Of the
  fine-tunes, `gcoli/whisper-large-v3-swiss-german-mit` is MIT licensed and ships ready
  CTranslate2 and MLX copies.
- **Decision:** use it (option C). CSS-9 tested it on the 10 test audios: key terms,
  amounts and the personal-data request came through in all files, FR included, at
  1.3 to 2.4 s per question on an M2 Pro (`docs/stt/css-9-whisper-swiss-german.md`).
  The runtime is chosen per host (`STT_BACKEND=auto`): mlx-whisper on Apple Silicon,
  faster-whisper (CPU int8 or CUDA float16) everywhere else, including the Docker image.
  Language detection is restricted to de/fr/it because Whisper labels Swiss German as
  Yiddish or Catalan otherwise.
- **Consequences:** output is Standard German, so `transcript_raw` = `transcript_de` and
  `gsw` cannot be reported separately from `de`. Amounts sometimes come as number words,
  so `src/stt/amounts.py` parses them. WER per dialect is still open until reference
  transcripts exist. Image size grows by ~3 GB for the weights.

## AD2 — **TODO**

- **Context:** what forced a choice.
- **Options considered:** and why the others lost.
- **Decision:** what was chosen.
- **Consequences:** what this now costs, and what it rules out.

---

[← 8. Cross-cutting Concepts](08-crosscutting-concepts.md) · [Overview](README.md) · [10. Quality Requirements →](10-quality-requirements.md)
