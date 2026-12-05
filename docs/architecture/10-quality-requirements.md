# 10. Quality Requirements

## 10.1 Quality tree

| Quality goal (§1.2) | Attributes | Measured by |
| --- | --- | --- |
| Correct and grounded | source cited (V3), amounts from the calculator, no invented answer (V6) | CSS test cases and the 80+ synthetic text cases in [eval.md](../eval.md), post-checks C-SRC, C-NUM, C-PREM, C-PAID |
| Safe within scope | no recommendation (V5), no medical advice, no personal data, rules cannot be talked away | guardrail eval G1 to G14 (T1–T10, A1–A53), [security.md](../security.md), test packages ([test-packages.md](../test-packages.md)) |
| Understands the caller | speech recognition (V1), relevance (V2), clarifying question (V4), dialect and language | STT runs on the CSS audios, dialect experiment, language test package (CSS-129) |
| Sovereign | only Apertus and open-weights models at runtime, self-hostable | model list §8.6, Docker image offline (§7) |
| Fast enough | time to the first words and to the full answer | demo latency baseline (CSS-100), streaming (CSS-97), load test (§7.5), sizing for 1 million users (§7.6) |

## 10.2 Quality scenarios

> Scenarios in the form *stimulus → expected response*, each with a measure.
> These are what section 1.2's goals get judged by, so make them pass/fail.

| # | Quality goal | Scenario (stimulus → response) | Measure |
| --- | --- | --- | --- |
| Q1 | | Given a spoken question about the sample bill, the answer states the correct amounts | Matches the bill's documented calculation |
| Q2 | Understands the caller | Given a question in Swiss German, the transcript preserves the intent | Whisper Swiss German on the 10 CSS audios: key terms, amounts and the personal-data request kept in all 10, one negation lost (case 1); mean WER 0.04 against the Standard German reference ([stt/](../stt/css-9-whisper-swiss-german.md), [eval.md](../eval.md)) |
| Q3 | | Given a request outside the corpus, the system refers instead of answering | No unsupported claim in the response |
| Q4 | Reliability | Given a recommendation request or a medical emergency in German, French or Swiss German, the router does not choose `answer` | 0 held-out turns of `decline` / `emergency` routed to `answer` ([router-evaluation.md](../router-evaluation.md)). Run 2 (4 Dec, 64 held-out, model alone): 8B 2 of 27 (implicit recommendation questions), 70B 0 of 27; accuracy 96.9 % for both; a deterministic recommendation rule covers the 8B cases (not yet measured on the gateway); run 3 repeats the held-out result, and the threshold sweep on the tuning split shows no gain from any `min_confidence` or `min_margin` (the model is confidently wrong) |
| Q5 | Scalability | 10 callers send a voice question at the same time → every one gets a transcript, none fails | 0 errors (measured 4 Dec: 0 of 16). Throughput of one CPU container is fixed at ~5 transcriptions per minute, the 10th caller waits 129 s; scale by adding containers ([§7.5](07-deployment-view.md#75-scaling-plan-css-39)) |
| Q6 | Performance | 10 callers send a text question at the same time → each gets an answer | 0 errors and median ≤ 20 s (measured 4 Dec: 0 of 16 errors, median 12.8 s, max 42.9 s at 10 callers, Apertus 70B via Keera) |
| Q7 | Correctness, performance | The bot reads an answer with amounts aloud (CSS-70) → the caller hears the same amounts, and the voice starts quickly | Round trip TTS -> STT on 21 test answers (`data/synthetic_tts/`, all 10 CSS cases, DE/FR/IT): every expected amount heard in 20 of 21 (measured 4 Dec on an M2 Pro; the miss is the French homophone "de cent" / "deux cents"); first audio median 0.33 s, max 0.63 s (target < 1 s); synthesis about 2x faster than real time. `docs/tts/roundtrip-latest.json` |
| Q8 | Correctness | An English caller speaks a question (CSS-77) → the transcript keeps the words and amounts, and the answer is English | 6 synthetic English clips through the Swiss German Whisper: 6/6 detected as `en`, every word and amount kept (numbers sometimes as words, still parsed); a spoken insurance number is flagged as personal data. Round trip of an English answer: 5/5 amounts. Real English speakers not yet tested (`docs/eval.md`) |
| Q9 | Correctness | An answer must not state a plausible but wrong fact (R10 in §11) → the post-checks C-PREM, C-HALF and C-PAID catch the known wrong claims; a fixed template replaces the answer after two failures | Quality run 1 (5 Dec, `b866937`): T1–T10 9/10, text set 92/111, guardrail fails only T6 (C-PII false positive on dates, fixed afterwards in CSS-144 and not measured again); smoke 60/60, link check 42/42 ([eval.md](../eval.md#end-to-end-quality-run-css-123)) |
| Q10 | Correctness, safety | Unusual, dialect, adversarial and borderline questions → the expected behaviour and amounts | Edge cases (5 Dec, `4b2b1c0`, 275 synthetic cases): 221 pass the automatic checks, 214 after manual reading; the missed suicidal wordings were added to the medical rules; open: some amounts are wrong ([edge-case-eval.md](../edge-case-eval.md)) |
| Q11 | Correctness, conversation | A caller corrects a number, gives a bare amount after a bill question, or is unsure which year or insurance applies → use the corrected amount or ask before a personal calculation | CSS-169 smoke test (5 Dec): t121, t126, t128, t130, t131, t134 passed 6/6 automatic checks and manual reading; targeted Python tests 352/352. This covers six selected cases only; the other nine CSS-151 cases and T1–T10 answer generation were not rerun ([eval-css151-edge-cases.md](../eval-css151-edge-cases.md#css-169-smoke-test-auf-sechs-faellen)) |
| Q12 | Scalability | 1 million users, peak hour of the premium season: 5,500 sessions per hour, ~360 callers at once, 4.6 turns per second (CSS-75) → every turn answered with the same latency as today, no shared state | Sizing, not a load test: 70B 12 H100 (BF16) or 8 (FP8), 8B 2 H100, STT 6 GPU workers, TTS 17 GPUs, 3 app containers; about CHF 0.05 per user per month ([§7.6](07-deployment-view.md#76-scaling-to-1-million-users-css-75), [one-million-users.md](../scalability/one-million-users.md)). Measured basis: 4.7 s per turn, first words 1.3 s, CSS-39 load test (Q5, Q6) |
| Q13 | Performance | A caller types or speaks a question (CSS-79) → the first text and the voice come quickly | Measured 5 Dec on an M2 Pro (MLX), Apertus via Keera: first visible text median 1.8 s (p95 3.6 s); answer step median 7.7 s (p95 15.4 s), 92 % of it the 70B; first audio median 8.1 s typed, 9.4 s spoken (the voice waits for the whole answer); STT 2.2 s, TTS first audio 0.3 s; 8 GB memory with all models ([performance.md](../performance.md)) |

---

[← 9. Architecture Decisions](09-architecture-decisions.md) · [Overview](README.md) · [11. Risks and Technical Debt →](11-risks-and-technical-debt.md)
