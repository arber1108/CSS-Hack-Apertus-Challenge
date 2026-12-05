# Scalability check (CSS-39)

Scaling to 1 million users (CSS-75): [one-million-users.md](one-million-users.md), summary in arc42
[§7.6](../architecture/07-deployment-view.md#76-scaling-to-1-million-users-css-75).

A small load test of the API plus a rough sizing estimate. The results and the scaling plan are
in arc42 [§7.5](../architecture/07-deployment-view.md#75-scaling-plan-css-39) and
[§10.2](../architecture/10-quality-requirements.md#102-quality-scenarios) (Q5, Q6). This folder holds
the raw reports, one JSON file per run (`<date>-<target>-<label>.json`).

## How to run it again

The answer step and the STT setup still change, so run this again before the submission and add the
new numbers to §7.5 and §10.2.

1. Start the server under test, e.g. `docker compose up` (CPU, faster-whisper, port 8000) or
   natively on the Mac with MLX: `uv run uvicorn src.api.main:app --port 8023`.
2. STT, the 10 CSS audios, 1 / 5 / 10 users at once, one request each:

   ```bash
   uv run python scripts/load_test.py --url http://localhost:8000 --target stt --rounds 1 --docker --label docker-cpu-int8
   ```

3. Answer step, the 10 CSS questions as text. Every turn calls Apertus on the shared Keera gateway,
   so keep `--rounds 1`:

   ```bash
   uv run python scripts/load_test.py --url http://localhost:8000 --target answer --rounds 1 --docker --label docker-cpu-int8
   ```

Add `--server-pid <uvicorn PID>` for a native server to also record its CPU and memory. The script
stops on a thermal warning, memory pressure or 90 % RAM (same guard as the STT model tests) and
writes the report anyway. It stores only status codes and timings, no question or answer text.

## Runs

| Date | Setup | Report |
|---|---|---|
| 4 Dec 2026 | Docker, faster-whisper CPU int8 (4 vCPU, 3.8 GB), Apertus 70B via Keera | `20261204-*-docker-cpu-int8.json` |
| (rerun) | before submission: Docker again, and MLX on the Mac if the weights are available | |
