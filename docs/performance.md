# Performance of the whole application (CSS-79)

Where the time, the memory and the CPU go, stage by stage, for a typed and a spoken question.
Measured on 5 Dec 2026 between 09:50 and 10:15 on `main` at `ae26deb`. Nothing in the pipeline was
changed for the measurement: the numbers come from the timings the answer step already keeps
(`record["timings"]`, CSS-100) plus a timer around STT and TTS.

## Method

`scripts/benchmark_performance.py` runs the pipeline in one process, as the server does:

```bash
uv run --group search python scripts/benchmark_performance.py --runs 2 --testset 6 --out perf.json
uv run --group search python scripts/benchmark_performance.py --startup 8010   # server start only
```

- **Typed:** the 10 CSS questions (T1 to T10, `data/guardrail_cases.json`), two runs, plus 6 questions
  from the text test set (one per behaviour: t001, t033, t041, t051, t058, t003). The 70B answer is
  streamed as in `POST /api/answer/stream` (AD20), so the time to the first checked sentence is real.
  A second, text-only run (one run, same 16 questions) added the "first visible text" timer.
- **Spoken:** the 10 CSS audio files (`data/NN_*.wav`, 14 to 28 s each) through STT, then the
  same answer step on the transcript, then TTS on the answer.
- **Spoken answer:** Qwen3-TTS on the checked answers of T1 to T10 (178 to 527 characters).
- **Server start:** uvicorn started 3 times on port 8010; time until STT, TTS and the hybrid
  search log "ready", and the memory of the server process once all three are loaded.
- **Widget:** `npm run build` in `frontend/`, then the built page served locally and loaded in the
  Claude desktop app's built-in browser (Chromium), timings from the Navigation Timing API.
- **Not stored:** only case ids, routes and numbers; no question, transcript or answer text (CSS-30).

"Local checks" is the answer step's total minus the model and search calls: guardrails, router
rules, calculator, fact and output checks and prompt building, all plain Python.

**Hardware.** MacBook Pro, Apple M2 Pro (12 cores), 32 GB, macOS 27.2, Python 3.12.16. STT:
`gcoli/whisper-large-v3-swiss-german-mit-mlx-q8` (MLX, GPU). TTS: Qwen3-TTS 0.6B CustomVoice, MLX bf16
(GPU). Search: BM25 + `BAAI/bge-m3` (sentence-transformers, PyTorch). Apertus v1.5 70B and 8B on the
shared Keera gateway (about 150 teams; times include the network). Weights were already in the local
Hugging Face cache, so the load times below are warm-disk times, not first downloads.

**Docker on CPU: not measured** in this run (Docker was not running on this machine). The last Docker
numbers are the load test of 4 Dec (arc42 [§7.5](architecture/07-deployment-view.md#75-scaling-plan-css-39)):
STT about 12 s per CSS audio on 4 vCPU (faster-whisper int8), answer p50 15.4 s with 5 callers.

## Time per stage

Turns that end in a fixed reply (clarify, handover, medical referral; 18 of 52) take 0.01 to 0.17 s
and make no 70B call; they are left out of the 70B, turn and end-to-end rows so they do not pull the
median down.

| Stage | n | Median (s) | p95 (s) | Max (s) |
|---|---:|---:|---:|---:|
| STT, Whisper Swiss German on MLX (per CSS audio, median 19 s of speech) | 10 | 2.20 | 2.58 | 2.58 |
| Router, Apertus 8B (one token) | 38 | 0.11 | 0.21 | 0.66 |
| Other 8B calls (calculator extractor, follow-up rewrite) | 26 | 0.35 | 1.39 | 2.45 |
| Hybrid search, BM25 + bge-m3 | 34 | 0.12 | 0.18 | 0.21 |
| Answer, Apertus 70B incl. network (all calls of the turn) | 34 | 7.13 | 14.84 | 17.61 |
| Answer, first streamed chunk of the 70B | 34 | 0.43 | 3.05 | 3.37 |
| Local checks (guardrails, calculator, fact and output checks) | 52 | 0.02 | 0.04 | 0.06 |
| **First visible text** (first checked sentence in the widget) | 10 | **1.82** | 3.58 | 3.58 |
| Answer step total, text in, checked text out | 34 | 7.67 | 15.39 | 17.74 |
| TTS, time to first audio | 10 | 0.28 | 0.30 | 0.30 |
| TTS, total (median 30 s of speech, real-time factor 0.58) | 10 | 17.23 | 27.03 | 27.03 |
| **End to end typed**, question sent to first audio | 27 | **8.10** | 12.59 | 18.02 |
| **End to end spoken**, audio sent to first audio (7 answered by the 70B) | 7 | **9.37** | 17.85 | 17.85 |

Where the answer step's time goes (sum over the 34 turns with a 70B call): **70B 92 %**, other 8B
calls 4 %, router 1.5 %, search 1.5 %, local checks under 1 %.

Widget times are taken from the pipeline, not from a browser session against the gateway: the widget
shows the first checked sentence as it arrives (`text` event, AD20), so "first visible text" is the
time to the first `on_text` callback. It starts the voice only after the `final` event
(`frontend/src/app/voicebot.ts`, `player.play(...)`), so first audio is the whole answer step plus TTS
time to first audio. The HTTP and SSE overhead on localhost is a few milliseconds.

The gateway varies with the time of day: the same T1 to T10 at 04:30 gave a 70B median of 4.9 s
([eval.md, CSS-100](eval.md#demo-latency-baseline-css-100)), at 10:00 7.1 s, and the two runs of this
measurement differ by 2 s in the median (6.4 s and 8.6 s).

## Start, memory and CPU

| What | Value |
|---|---|
| Server start, STT ready | 4.1 to 4.6 s (3 starts) |
| Server start, `/health` answers `ok` | 6.7 to 6.8 s |
| Server start, TTS ready (background thread) | 8.8 to 9.4 s |
| Server start, hybrid search ready (bge-m3, background thread) | 13.0 to 14.3 s |
| Load one after the other in one process: STT / bge-m3 / TTS | 9.8 s / 10.7 to 15.9 s / 4.4 s |
| Memory of the server, all models loaded (macOS footprint) | **7.8 to 8.0 GB** (RSS 3.7 to 5.1 GB) |
| of it: bge-m3 + index alone (footprint, text-only run) | 3.6 GB |
| of it: MLX (Metal) peak, STT + TTS | 2.4 GB after STT, 4.6 GB with TTS, 4.9 GB peak while speaking |
| CPU of the server process during typed turns | 0.05 cores on average (it waits for the gateway) |
| CPU during STT and TTS | 0.4 to 0.6 cores (the work runs on the GPU) |
| CPU of the whole Mac during the run | median 11 %, max 42 % |
| GPU utilisation | not measured (needs `sudo powermetrics`); the GPU memory is the MLX row above |

RSS is not the number to watch on a Mac: it leaves out Metal buffers and drops when macOS compresses
pages (it fell from 1.9 GB to 0.9 GB while bge-m3 loaded). The footprint is what Activity Monitor shows
as "Memory", and 8 GB of it on a 32 GB Mac, next to a browser, an IDE and the widget build, explains the
memory pressure warning seen on 4 Dec.

**TTS load race.** The race of 4 Dec (TTS and search import `transformers` at the same time, one gets
"cannot import name 'AutoTokenizer'" and the voice silently stays off) is fixed on `main` by
`_preload_transformers()` in `src/api/main.py`, which resolves the import once before both threads
start. In 4 starts with `--group search` the TTS was ready every time and the log had no import error.

## Widget

| What | Value |
|---|---|
| Build (`ng build`, production) | 1.9 s |
| `main.js` | 383 kB raw, 123 kB with brotli (Angular's estimate), 139 kB with gzip -9 |
| `styles.css`, `index.html` | 2.8 kB, 7.3 kB |
| Load on localhost, first time: DOMContentLoaded / load / first contentful paint | 84 / 96 / 320 ms |
| Load on localhost, cached: DOMContentLoaded / first contentful paint | 20 to 25 / 240 to 276 ms |
| Open a chat ("Neues Gespräch starten" until the input is there) | 14 ms |

The bundle stays below the 500 kB warning budget in `angular.json`. The backend serves it with
`StaticFiles` and no compression (`src/api/main.py` has no `GZipMiddleware`), so a phone downloads
383 kB instead of about 130 kB: about 0.3 s more on a fast 4G link and about 5 s more on a slow 3G link
(400 kbit/s).

## Top 3 bottlenecks

### 1. The 70B answer (92 % of the answer step, median 7.1 s, p95 14.8 s)

Everything else in the answer step together takes under 0.6 s at the median. The time grows with the
length of the answer (the answers of T1 to T10 read aloud are 9 to 47 s of speech, median 30 s) and
with the load on the shared gateway, and a draft that fails a check costs a second 70B call (T2).

**Fix:** a shorter answer, set by the prompt and by `max_tokens`, so the 70B writes fewer tokens: the
answer to "what is a Franchise" fits in 2 or 3 sentences plus sources. Streaming (CSS-62) already
hides most of the wait for the reader: the first sentence shows after 1.8 s. **Expected gain:**
generation time is about proportional to the output tokens, so answers half as long cut the median from
about 7 s to about 4 s, and the p95 more, because the long answers are the slow ones. Follow-up of
**CSS-60** (latency); proposed new issue "Shorter answers: cap the 70B output for the demo", to be
checked against the 10 CSS cases and the text set before it is switched on.

### 2. The voice starts only after the whole answer (first audio 8.1 s typed, 9.4 s spoken)

TTS itself is fast: first audio after 0.28 s and about 1.7 times faster than real time. But the widget
asks for the voice only after the `final` event, so the caller sees the first sentence at 1.8 s and
hears it at about 8 s.

**Fix:** speak the checked sentences as they stream (the `text` events of AD20 only carry sentences
that already passed the sentence checks): the widget sends the first sentence to `/api/tts` at once and
queues the next ones; on a `reset` event (CSS-98) it stops the voice like it clears the text. **Expected
gain:** first audio at about 1.8 + 0.3 = **2.1 s** instead of 8.1 s for a typed question, and about
4.3 s instead of 9.4 s for a spoken one. Extends **CSS-62** (streaming); proposed new issue "Speak the
answer while it streams". A UI change, so standards, Figma frames and the manual test apply.

### 3. Memory: 8 GB with all models, 3.6 GB of it for a 0.1 s search

The server's footprint is 7.8 to 8.0 GB. bge-m3 (568M parameters, loaded by sentence-transformers in
float32) takes about 3.6 GB to embed one short query per turn, and it is also the slowest model to load
(13 to 16 s). This is what limits how many server instances fit on one machine (CSS-75) and what caused
the memory pressure on the Mac.

**Fix:** load bge-m3 in float16 (or as an int8 ONNX export).
**Expected gain:** about 1.5 to 2 GB less memory and a faster start, with the same ranking (to be
checked with `python -m src.retrieval check`). A cache of query embeddings for repeated questions
(**CSS-45**) would save at most the 0.12 s search time per turn, so it is not a latency fix; it helps
only at high load, and it holds caller text in memory, which must stay within CSS-30 (in memory only,
no logs, short lifetime). Proposed new issue "bge-m3 in float16 to halve the search model's memory".

**Smaller items.** Serve the widget compressed (`GZipMiddleware` or pre-compressed files): 383 kB to
about 130 kB, a one-line change. STT is not a latency problem on the Mac (2.2 s for 19 s of speech) but
is the throughput limit in Docker on CPU (about 12 s per audio, one at a time, §7.5).

## Numbers for scaling (CSS-75)

Per server instance (M2 Pro, MLX), from the measurements above:

| Resource | Per turn or per instance | What it means |
|---|---|---|
| Memory per instance, all models | about 8 GB (about 6 GB with bge-m3 in float16) | 3 to 4 instances per 32 GB machine |
| STT time per spoken question | 2.2 s on the GPU (real-time factor 0.11); about 12 s on 4 CPU cores in Docker | about 27 per minute per Mac instance, about 5 per minute per CPU container (one at a time) |
| TTS time per answer | 17 s for 30 s of speech (real-time factor 0.58) | one instance speaks about 1.7 answers at once in real time; at 30 s of speech per answer, about 3.5 answers per minute |
| Search per turn | 0.12 s | about 500 per minute per instance; not a limit |
| Local checks per turn | 0.02 s of CPU | not a limit |
| Our backend's CPU during a typed turn | 0.05 cores for 7 to 8 s | thousands of typed turns per minute per machine; the limit is the gateway |
| Apertus calls per answered turn | 1 router (8B, one token) + 0 to 2 other 8B + 1 to 2 70B | the 70B is 92 % of the wait; the gateway's 70B throughput decides the cost at scale |
| Fixed replies (clarify, handover, medical) | 0.01 to 0.17 s, no model call | 35 % of the turns in this mix cost no 70B call |
| Server start | about 14 s until every model is ready | new instances can be added within a minute when load grows |
| Widget download | 383 kB once (130 kB compressed), then cached | a CDN-free static file; negligible next to the audio |

Put together: for voice, TTS is the scarcest local resource per instance (about 3.5 spoken answers per
minute), then STT on CPU; for text, only the Apertus gateway matters.

What this changes in the 1 million users sizing ([scalability/one-million-users.md](scalability/one-million-users.md)):
the container memory estimate of 8 to 10 GB with TTS is confirmed (7.8 to 8.0 GB measured on the Mac);
the TTS speed it calls "the least known number" is now measured for one stream on an M2 Pro (1.7 times
real time, first audio 0.28 s); and its 70B time of 4.9 s per call was measured at 04:30, while at
10:00 the shared gateway gave 7.1 s, so about 1.5 times as many 70B calls are in flight at the same
load when the gateway is busy.
