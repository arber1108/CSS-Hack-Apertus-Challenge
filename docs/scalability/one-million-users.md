# Scaling to 1 million users (CSS-75)

How many machines the voicebot needs when 1 million insured people can use it, and why it can grow
by adding machines. Summary and diagram: arc42 [§7.6](../architecture/07-deployment-view.md#76-scaling-to-1-million-users-css-75),
quality scenario Q11 in [§10.2](../architecture/10-quality-requirements.md#102-quality-scenarios).

Every number is marked **measured** (with its source) or **assumption** / **estimate**. Nothing here
was load-tested at this scale; the plan turns measured per-turn costs into a sizing.

## 1. Measured per-turn costs (input to the sizing)

| Stage | Measured | Source |
| --- | --- | --- |
| Whole answer turn (typed) | 4.7 s median, 15.3 s max (T1–T10, 2 runs) | [eval.md, CSS-100](../eval.md#demo-latency-baseline-css-100) |
| First words with streaming | 1.3 s median, 2.9 s max | [eval.md, CSS-97](../eval.md#time-to-first-word-with-streaming-css-97) |
| Apertus 70B answer call | 4.9 s median; 7 of 10 turns need it (fixed replies need none); about 1 case in 20 needs a second draft | eval.md, CSS-100 and the A/B runs (78 calls for 115 cases) |
| Apertus 8B calls (router, calculator inputs) | 0.1 s and 0.3 s median; 1.4 calls per turn | eval.md, CSS-100 |
| Hybrid search (BM25 + bge-m3) | 0.1 s median | eval.md, CSS-100 |
| 70B prompt with retrieval | about 22,000 characters (about 6,000 tokens, **estimate** at 3.7 characters per token) | eval.md, retrieval A/B (4 Dec) |
| Speech to text, GPU | 1.3 s per question (Whisper Swiss German, MLX on the Mac) | eval.md, 4 Dec 22:40 |
| Speech to text, CPU | 12 s per question on 4 vCPU; one container does about 5 per minute whatever the load | [§7.5](../architecture/07-deployment-view.md#75-scaling-plan-css-39), CSS-39 |
| Text to speech | first audio 0.33 s median; synthesis about 2x faster than real time (Qwen3-TTS, M2 Pro) | §10.2 Q7 |
| Container | image 7.1 GB, 6.2 GB of it model weights; 8–10 GB RAM with TTS loaded (**estimate**) | team measurement 5 Dec, not yet recorded with a commit in §7.4 |

The 70B call is the whole wait: router, 8B calls and search together stay under 1 s.

## 2. Load model: from 1 million users to requests per second

| # | Assumption | Value | Result |
| --- | --- | --- | --- |
| A1 | Users who can use the bot | 1,000,000 | |
| A2 | Sessions per user per year (a bill arrives, the premium letter in autumn) | 2 | 2,000,000 sessions per year |
| A3 | Share of the year in the busiest month (premium season) | 20 % | 400,000 sessions in that month |
| A4 | Busy hours in that month | 22 working days x 10 h = 220 h | 1,820 sessions per hour on average |
| A5 | Peak hour versus average hour | x 3 | **5,500 sessions per hour = 1.5 per second** |
| A6 | Questions per session | 3 | **4.6 turns per second** (16,400 per hour) |
| A7 | Session length | 4 min | **about 360 sessions at the same time** (Little's law: 5,500/h x 4/60 h) |
| A8 | Spoken questions | 70 % of turns | 3.2 transcriptions per second |
| A9 | Answers read aloud, about 40 s of speech each | 50 % of answers | 2.3 syntheses per second = 92 s of speech per second |

360 people talk to the bot at the same time, but most of that time they speak or read. Only
**about 22 turns are being worked on at any moment** (4.6 turns/s x 4.7 s per turn). That is the
number the servers have to carry.

**Stress case: x 10** (5.5 % of all users in one hour, e.g. the day the premium letters arrive):
46 turns per second, about 3,600 sessions and 210 turns in work at once.

## 3. Sizing per stage (design peak, 4.6 turns per second)

Rule: instances = rate x time per request / 70 % utilisation, rounded up; plus one spare replica for
the two Apertus pools (the 70 % leaves the headroom for STT and TTS).

| Stage | Load at peak | Sizing | Basis |
| --- | --- | --- | --- |
| **Apertus 70B (answer)** | 0.75 calls per turn = 3.4 calls/s; about 17 calls in flight (3.4 x 4.9 s) | **12 H100** in BF16 (3 vLLM replicas x 4 GPUs, 1 of them spare); **8 H100** in FP8 (4 replicas x 2, 1 spare) | compute and a published benchmark, see below |
| Apertus 8B (router, calculator inputs, follow-up rewrite) | 1.4 calls per turn = 6.4 calls/s, short answers | 2 H100 (1 + 1 spare) | **estimate**: about 3,000 prompt tokens per call, 0.3 PFLOP/s |
| Speech to text (Whisper) | 3.2/s | 6 GPU workers (one L40S class GPU each), **or** 55 CPU containers of 4 vCPU (220 vCPU, about 110 GB RAM) | measured 1.3 s (GPU) and 12 s (CPU) per question; GPU assumed at least as fast as the Mac |
| Text to speech (Qwen3-TTS) | 92 s of speech per second | 17 GPUs (L40S class) | **estimate**: one GPU makes 8 s of speech per second (8 voices at real time), not measured: 92 / 8 / 0.7; the least known number here |
| App tier (FastAPI, guardrails, calculator, BM25 + bge-m3 search) | 22 turns in work, 3.2 searches/s x 0.1 s | 3 containers (CPU only), across 2 sites | one uvicorn worker holds 40 calls (thread pool); 3 for failover, not for load |

**Why the 70B needs 8 to 12 GPUs.** The work is mostly reading the prompt (prefill), not writing.
One token through a 70B model costs about 2 x 70 billion = 1.4 x 10^11 operations. One answer call
reads about 6,000 prompt tokens and writes about 350 (**estimate**; the limit is 700):
6,350 x 1.4 x 10^11 = 0.9 x 10^15 operations. At 3.4 calls/s that is **3 x 10^15 operations per
second**. One H100 does about 1 x 10^15 per second in BF16 (2 x 10^15 in FP8) at its peak; at 40 %
of peak that is 0.4 (0.8). So 3 / 0.4 = **8 H100 in BF16** (2 replicas of 4) or **4 in FP8** (2 replicas of 2), plus
one spare replica. Cross-check: NVIDIA's published NIM table for Llama 3.3 70B (a model of the same
size) on 2 H100 in FP8 with 5,000 tokens in and 500 out reports about 620 tokens/s at 25 calls at
once with 0.7 s to the first token ([NVIDIA NIM benchmarks](https://docs.nvidia.com/nim/benchmarking/llm/1.0.0/performance-tables/llm-1_8-llama3_3-70b.html),
row mapping not fully verified), i.e. about 1.25 calls/s per pair: 3 pairs (6 H100) for our 3.4 calls/s, more than the compute estimate
of 4. The plan takes the higher number: FP8 = 3 pairs + 1 spare pair = **8 H100**; BF16 = 2 x 4 + 1 spare x 4 = **12 H100**.

**Stress case (x 10).** Everything grows linearly: about 80 H100 for the 70B in BF16 (40 to 60 in FP8),
about 10 for the 8B, 60 STT GPU workers, about 165 TTS GPUs (or TTS off), 8 app containers. Linear growth is what a
stateless design buys; the levers in section 5 bring the GPU count down.

## 4. Why it scales horizontally

- **The backend keeps no state.** The server stores no conversation (CSS-30, AD10); the browser
  sends the last 5 exchanges with each turn. Any request can go to any container: no shared
  database, no sticky sessions. More load means more identical containers behind a load balancer.
- **Each stage scales on its own.** The two Apertus models are separate vLLM pools behind one
  OpenAI-compatible URL (`LLM_BASE_URL`, `LLM_NAME`, `LLM_NAME_FAST`); vLLM batches calls from all
  containers (continuous batching). Today STT and TTS run inside the app container; at this scale
  they move to their own GPU pools behind the same functions (not built).
- **Two steps.** Step 1 works today without code changes: N copies of the image behind a load
  balancer, Apertus on own vLLM servers (only `LLM_BASE_URL` changes, §7.1). Step 2: separate STT
  and TTS pools, so GPUs go where the load is.
- **Sovereign.** Every part runs on CSS's own infrastructure or a Swiss cloud: Apertus and the
  speech models are open weights and run offline (`HF_HUB_OFFLINE=1`); no external API anywhere in
  the plan (§7.1).

## 5. Bottlenecks and levers

| Rank | Bottleneck | Lever | Expected gain |
| --- | --- | --- | --- |
| 1 | Apertus 70B prefill (about 6,000 prompt tokens per call) | FP8 weights | half the compute; about a third fewer GPUs with spare (12 → 8); needs the T1–T10 gate on the FP8 model |
| | | vLLM prefix caching: the prompt files and always-sources are the same in every call; put them first | saves the prefill of the shared part (share to be measured) |
| | | Fewer prompt tokens: retrieval already cut the prompt from 81k to 22k characters (measured, 4 Dec) | done |
| | | Cache whole answers for frequent general questions (no amounts, no history) | each hit skips the 70B; not built (CSS-45 caches only retrieval, which is 0.1 s) |
| | | Apertus 8B for simple explain questions | about 9x fewer operations per call; needs the CSS gate and the guardrail eval |
| 2 | Text to speech, if many answers are read aloud | Speak only on request, stop with "Stopp", cache audio of fixed replies; `TTS_ENABLED=0` under overload (the text stays the answer) | up to all 17 TTS GPUs |
| 3 | Speech to text on CPU (5 per minute per container, measured) | GPU workers, batching | 55 CPU containers → 6 GPU workers |

**Waiting time under load.** Streaming (CSS-62, CSS-97) shows the first words after 1.3 s while the
70B is still writing, so a slightly longer queue at peak is felt much less. The published NIM row
above keeps the first token under 1 s at 25 calls at once.

## 6. Rough cost

Swiss cloud on-demand list prices (Hikube, as listed on [getdeploying.com](https://getdeploying.com/hikube),
5 Dec 2026): H100 USD 3.72, L40S USD 1.73 per GPU-hour. Always on at design peak (730 h per month):

| Pool | GPUs | USD per month |
| --- | --- | --- |
| Apertus 70B (BF16 / FP8) | 12 / 8 H100 | 32,600 / 21,700 |
| Apertus 8B | 2 H100 | 5,400 |
| Speech to text | 6 L40S | 7,600 |
| Text to speech | 17 L40S | 21,500 |
| App tier | 3 CPU VMs | about 500 |
| **Total** | 14 H100 + 23 L40S (BF16) | **about 67,600 (FP8: 56,700)** |

**Order of magnitude: CHF 45,000 to 55,000 per month** (at about 0.8 CHF per USD, **assumption**), or
about **CHF 0.05 per user per month** (about CHF 0.30 per session), with capacity for the peak hour of the busiest month around the
clock. Outside the premium season the load is several times lower: in a cloud the pools can shrink,
on-premise the same GPUs can serve other Apertus workloads. Without read-aloud the TTS pool falls
away (minus about a third). Prices are list prices of one provider and change; get a quote before planning.

## 7. One slide for the pitch

> **1 million users, same design, more boxes.**
> Peak hour of the premium season: 5,500 sessions per hour, 360 callers at once, 22 answers in work.
> Stateless backend, history stays in the browser → any container answers any turn; each model scales on its own.
> Apertus 70B is the bottleneck: 8–12 H100 at peak; STT, TTS and search on smaller GPUs and CPUs.
> All on-premise or Swiss cloud, open weights, no external API. About CHF 0.05 per user per month.

## 8. Not measured yet

More than 10 callers at once, any datacenter GPU, vLLM with Apertus under our prompt mix, TTS on a
GPU server, real prompt token counts (the 3.7 characters per token is an estimate). The load test
(`scripts/load_test.py`, [README](README.md)) can run against a vLLM deployment as soon as one exists.
