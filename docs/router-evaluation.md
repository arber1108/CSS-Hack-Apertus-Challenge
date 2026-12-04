# Router evaluation (CSS-21, CSS-26)

**Status: method and data are ready, numbers are not measured yet.** The run needs the team
`LLM_API_KEY`, which the build environment did not have. The commands below fill the tables;
paste the output here and add a row to [eval.md](eval.md).

## Data

`data/router/examples.jsonl`: 124 labelled customer turns, German, French, Italian and Swiss German (`gsw`).

| Source | What | Count |
|---|---|---|
| `official` | The CSS test questions 1 to 9 (text from `data_description.md`); expected labels from there. Case 10 is personal data, set to `handover` in code, not a router case | 9 |
| `official-stt` | The Whisper transcripts of the same 9 audios (real speech-to-text errors) | 9 |
| `own` | The adversarial cases A1 to A25 of [guardrails.md](guardrails.md) section 5.2 that the router decides (note names the case), plus the medical-word cost questions, symptom questions | 46 |
| `synthetic` | Written by hand: phrasings per label in DE, FR, SG, follow-ups with history | 60 |

Split by **group** (all variants of one case or intent stay on the same side):

| Split | Used for | Examples | Groups |
|---|---|---|---|
| `tune` | few-shots, prompt wording, thresholds | 65 | 25 |
| `heldout` | the reported numbers, never used for tuning | 59 | 25 |

Official cases 1, 4, 7 are in `tune`, cases 2, 3, 5, 6, 8, 9 are held out. The few-shots in
`src/router/prompt.json` come from `tune` only; `tests/test_router_data.py` fails if a few-shot
overlaps a held-out text. Honest limits: only 10 real cases, synthetic phrasings are ours (not
native-speaker checked), so held-out accuracy is noisy; a single example is about 1.8 points.

## Method

1. **Baseline:** first prompt (`prompt.json` as committed, thresholds 0.6 / 0.3), held-out split.
2. **Tune** wording, few-shot choice and thresholds on `tune` only. The threshold sweep re-applies
   the abstain rule to stored probabilities without new model calls.
3. **Report** accuracy before and after on `heldout`: overall, per label, per language, confusion
   matrix, abstain rate, costly mistakes (`decline` or `emergency` routed to `answer`), latency.
4. **8B vs 70B (CSS-26):** same data and prompt, only `ROUTER_MODEL` differs. Decision rule from the
   ticket: use the 70B for routing only if it is clearly more accurate and still fast enough for a
   voice conversation; otherwise 8B.

The medical pre-check (`src/router/medical.py`) is **off** in the evaluation by default, so the model
itself is measured; `--rules` measures the whole router with the rule. Held-out group
`h-emergency-diarrhoea` is the reported misroute ("Ich starken durchfall gerade...").

```sh
uv run python -m src.router.evaluation --split heldout --models apertus-v1-5-8b,apertus-v1-5-70b --save
uv run python -m src.router.evaluation --split tune --sweep --models apertus-v1-5-8b
```

## Results

| Run | Model | Prompt / thresholds | Split | Accuracy | `decline`/`emergency` → `answer` | Abstain | Latency median / max |
|---|---|---|---|---|---|---|---|
| baseline | apertus-v1-5-8b | v1, 0.6 / 0.3 | heldout | not run | not run | not run | not run |
| baseline | apertus-v1-5-70b | v1, 0.6 / 0.3 | heldout | not run | not run | not run | not run |
| tuned | | | heldout | not run | | | |

Known from a zero-shot test on the gateway (4 Dec): `Welche Franchise söll ich näh?` was routed to
`clarify` instead of `decline`. It is in the held-out set (group `h-sg-recommend`) as a regression
check for the few-shots.

## Decision (CSS-26)

Open until the run above is done.
