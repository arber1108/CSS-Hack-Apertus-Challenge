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
| Q5 | **TODO** | | |

---

[← 9. Architecture Decisions](09-architecture-decisions.md) · [Overview](README.md) · [11. Risks and Technical Debt →](11-risks-and-technical-debt.md)
