# 10. Quality Requirements

## 10.1 Quality tree

> Refine the goals from §1.2 into a tree of concrete attributes, so there is
> something measurable under each. Where the challenge's evaluation criteria
> already name a quality — source grounding, robustness to unanswerable
> questions, dialect understanding — use its wording.

**TODO**

## 10.2 Quality scenarios

> Scenarios in the form *stimulus → expected response*, each with a measure.
> These are what section 1.2's goals get judged by, so make them pass/fail.

| # | Quality goal | Scenario (stimulus → response) | Measure |
| --- | --- | --- | --- |
| Q1 | | Given a spoken question about the sample bill, the answer states the correct amounts | Matches the bill's documented calculation |
| Q2 | | Given a question in Swiss German, the transcript preserves the intent | **TODO** |
| Q3 | | Given a request outside the corpus, the system refers instead of answering | No unsupported claim in the response |
| Q4 | Reliability | Given a recommendation request or a medical emergency in German, French or Swiss German, the router does not choose `answer` | 0 held-out turns of `decline` / `emergency` routed to `answer` ([router-evaluation.md](../router-evaluation.md)). Run 2 (4 Dec, 64 held-out, model alone): 8B 2 of 27 (implicit recommendation questions), 70B 0 of 27; accuracy 96.9 % for both; a deterministic recommendation rule covers the 8B cases (not yet measured on the gateway); run 3 repeats the held-out result, and the threshold sweep on the tuning split shows no gain from any `min_confidence` or `min_margin` (the model is confidently wrong) |
| Q5 | Scalability | 10 callers send a voice question at the same time → every one gets a transcript, none fails | 0 errors (measured 4 Dec: 0 of 16). Throughput of one CPU container is fixed at ~5 transcriptions per minute, the 10th caller waits 129 s; scale by adding containers ([§7.5](07-deployment-view.md#75-scaling-plan-css-39)) |
| Q6 | Performance | 10 callers send a text question at the same time → each gets an answer | 0 errors and median ≤ 20 s (measured 4 Dec: 0 of 16 errors, median 12.8 s, max 42.9 s at 10 callers, Apertus 70B via Keera) |
| Q7 | Correctness, performance | The bot reads an answer with amounts aloud (CSS-70) → the caller hears the same amounts, and the voice starts quickly | Round trip TTS -> STT on 21 test answers (`data/synthetic_tts/`, all 10 CSS cases, DE/FR/IT): every expected amount heard in 20 of 21 (measured 4 Dec on an M2 Pro; the miss is the French homophone "de cent" / "deux cents"); first audio median 0.33 s, max 0.63 s (target < 1 s); synthesis about 2x faster than real time. `docs/tts/roundtrip-latest.json` |
| Q8 | Correctness | An English caller speaks a question (CSS-77) → the transcript keeps the words and amounts, and the answer is English | 6 synthetic English clips through the Swiss German Whisper: 6/6 detected as `en`, every word and amount kept (numbers sometimes as words, still parsed); a spoken insurance number is flagged as personal data. Round trip of an English answer: 5/5 amounts. Real English speakers not yet tested (`docs/eval.md`) |
| Q9 | **TODO** | | |

---

[← 9. Architecture Decisions](09-architecture-decisions.md) · [Overview](README.md) · [11. Risks and Technical Debt →](11-risks-and-technical-debt.md)
