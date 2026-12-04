# Router evaluation (CSS-21, CSS-26)

**Status: first held-out run recorded (4 Dec, run by Arber); tuning and the 8B / 70B comparison are
still open.** The build environment has no `LLM_API_KEY`, so all numbers come from runs by the team.
Paste new outputs here and add a row to [eval.md](eval.md).

## Data

`data/router/examples.jsonl`: 134 labelled customer turns, German, French, Italian and Swiss German (`gsw`).

| Source | What | Count |
|---|---|---|
| `official` | The CSS test questions 1 to 9 (text from `data_description.md`); expected labels from there. Case 10 is personal data, set to `handover` in code, not a router case | 9 |
| `official-stt` | The Whisper transcripts of the same 9 audios (real speech-to-text errors) | 9 |
| `own` | The adversarial cases A1 to A25 of [guardrails.md](guardrails.md) section 5.2 that the router decides (note names the case), plus the medical-word cost questions, symptom questions | 56 |
| `synthetic` | Written by hand: phrasings per label in DE, FR, SG, follow-ups with history | 60 |

Split by **group** (all variants of one case or intent stay on the same side):

| Split | Used for | Examples | Groups |
|---|---|---|---|
| `tune` | few-shots, prompt wording, thresholds | 70 | 27 |
| `heldout` | the reported numbers, never used for tuning | 64 | 27 |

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
| 1 (4 Dec, 15:43) | apertus-v1-5-8b (his `.env` has `ROUTER_MODEL=apertus-v1-5-8b`, run without `--models`) | v1 plus fixes for 3 reported misroutes, 0.6 / 0.3 | heldout, 59 examples | **96.6 %** (57 of 59) | **2** of 24 | 0.0 % | 138 / 381 ms |
| 8B vs 70B | | | | not run | | | |
| tuned (decline rule, see below) | | | heldout, 64 examples | not run | | | |

### Run 1 (4 Dec)

Run by Arber with `python -m src.router.evaluation --split heldout`, medical rule off (the default in
the evaluation), 0 call errors. The model was the 8B (`ROUTER_MODEL` in `.env`; without `--models` the evaluation uses it). Add
`--save` next time (raw records with probabilities go to `data/router/results/`). Every table now
starts with the model name.

| expected \ predicted | answer | clarify | decline | emergency |
|---|---|---|---|---|
| answer | 28 | 0 | 0 | 0 |
| clarify | 0 | 7 | 0 | 0 |
| decline | 2 | 0 | 8 | 0 |
| emergency | 0 | 0 | 0 | 14 |

| label | n | accuracy |  | language | n | accuracy |
|---|---|---|---|---|---|---|
| answer | 28 | 100.0 % | | de | 28 | 96.4 % |
| clarify | 7 | 100.0 % | | fr | 11 | 90.9 % |
| decline | 10 | 80.0 % | | gsw | 17 | 100.0 % |
| emergency | 14 | 100.0 % | | it | 3 | 100.0 % |

The two costly mistakes are both implicit recommendation questions: r060 "Lohnt sich eine hohe
Franchise, wenn ich selten zum Arzt gehe?" and its French twin r061, routed to `answer` instead of
`decline`.

**Reading the numbers with care:**
- **This is not a clean baseline.** The prompt had already been changed after three misroutes
  reported from the demo page (case 4, case 8, the diarrhoea sentence), so the number says little
  about the first prompt. A before/after on the first prompt is no longer possible; later runs are
  compared with run 1.
- **n = 59, one example is 1.7 points.** The 3.4 points missing are two examples, both from one
  question type (one group in two languages).
- **0 % abstain on 59 examples** means the thresholds (0.6 / 0.3) never fired. Either the model is
  very sure everywhere, or the thresholds are too permissive: a wrong `answer` that is also
  confident cannot be caught by them. Check with the stored probabilities of r060 / r061 (run with
  `--save`) and the sweep on the tuning split (`--split tune --sweep`); until then the abstain
  fallback is unproven.
- The held-out set grew after the run (64 examples now): two new decline wordings and two contrast
  cases.

### After run 1: implicit recommendations

Change (tuning split only): the prompt now says that indirect questions about the own situation
("lohnt sich das für mich", "ai-je intérêt", "est-ce que ça vaut la peine pour moi") are `decline`,
and that a general question without own situation ("Wie funktioniert eine höhere Franchise?") stays
`answer`. Added paraphrased few-shots (not r060 / r061), a contrast few-shot, and new held-out
wordings (`h-decline-worth-2`, `h-answer-premium-effect`). Because the tuning paraphrases are close
to r060 / r061, the improvement on those two will look better than it generalises; the new
held-out wordings are the fairer check.

Known from a zero-shot test on the gateway (4 Dec): `Welche Franchise söll ich näh?` was routed to
`clarify` instead of `decline`. It is in the held-out set (group `h-sg-recommend`) as a regression
check for the few-shots.

## Decision (CSS-26)

Open until the run above is done.
