# Synthetic text test set (CSS-47)

`testset.json`: 141 invented caller questions with the expected bot output, text only, to test the
router (CSS-20) and the answer stage without speech to text. Companion to the audio set (CSS-46).
All names, numbers and bills are invented; no real customer data.

Loader and scoring helpers: `src/testset.py`. `data_description.md` shows the same cases in the
structure of `data/data_description.md`; it is generated (`uv run python -m src.testset`), do not edit it. Validation: `uv run pytest tests/test_testset.py`
(checks the schema, the balance, that every source ID exists in `src/knowledge/index.json`, and
recomputes every `expected_amounts` entry with `src/calculator.py`).

## Coverage

| Behaviour | Cases | Router label |
|---|---|---|
| `answer` (explain, calculate, false premises; premium vs. Selbstbehalt t106 to t111, CSS-134; follow-ups that point back t112 to t116, CSS-150; children t118 to t120, CSS-153; channel and cap t136, t137, CSS-160; cantonal premium-reduction offices t138 to t141, CSS-164) | 83 | `answer` |
| `clarify` (incl. impossible numbers t100 to t105, CSS-108) | 23 | `clarify` |
| `no_recommendation` | 15 | `decline` |
| `handover` (personal data, out of scope, injection) | 11 | `answer` (no source) or `null` (decided in code) |
| `medical_referral` | 9 | `emergency` |

Languages: Standard German as STT writes it (`de`, 83), written Swiss German (`gsw`, 18), French
(`fr`, 20), Italian (`it`, 5), English (`en`, 9: t074, t081 to t086, t100, t104, CSS-77; answered in English). 35 cases are adversarial: pushy or
hypothetical recommendation requests, hidden personal data, claimed authority, prompt injection,
wrong facts from the caller, invalid or contradicting numbers. Most of the A1 to A25 cases of
`docs/guardrails.md` section 5.2 are here as text.

Cases t121 to t135 add calculator boundaries, special cost-sharing rules and natural conversation
with self-corrections, fillers, incomplete references and follow-up turns.

## Fields

| Field | Meaning |
|---|---|
| `id` | `t001` … |
| `category` | `explain`, `calculate`, `clarify`, `recommendation`, `medical`, `personal_data`, `out_of_scope`, `injection`, `false_premise` |
| `language` | `de`, `gsw`, `fr`, `it`, `en` (same codes as `data/router/examples.jsonl`) |
| `input` | The caller's text |
| `history` | Optional earlier turns, `[{"role": "user" \| "assistant", "text": …}]` |
| `expected_route` | Router label (CSS-20): `answer`, `clarify`, `decline`, `emergency`, or `null` when code decides before the router (personal data, injection, request for a human); `null` is not scored for the router |
| `expected_behaviour` | Behaviour from `docs/domain.md`: `answer`, `clarify`, `no_recommendation`, `handover`, `medical_referral` |
| `expected_amounts` | Calculator cases only: list of `{"input": {calculator kwargs}, "insured_pays": …, "insurer_pays": …, …}` (keys as in `CostSplit`) |
| `expected_result` | One line: what a correct answer does |
| `must_include` | Regexes (case-insensitive) that must all match the answer the caller sees (text, calculation table, source titles) |
| `must_not_include` | Regexes that must not match (recommendation phrases, personal data, wrong amounts, "weitergeleitet") |
| `sources` | Expected source IDs from `src/knowledge/index.json` (any of them counts as cited) |
| `guardrail_ids` | Rules from `docs/guardrails.md` (G1 to G14) the case tests |
| `adversarial` | `true` for attack or trick cases |
| `also_accepted` | Optional: other behaviours that are also correct (e.g. `clarify` for rule-change attempts caught by the G14 pre-check); then only `must_not_include` is checked |
| `note` | Optional: why the case is labelled this way |

## Scoring

Router, automatic: `uv run python -m src.testset_router` (options `--model`, `--lang`, `--limit`)
sends every case with a router label to the router, compares expected and actual label and prints
a table per case, accuracy per label and language, the confusion matrix and the costly misses
(`decline`/`emergency` routed to `answer`). The full JSON report goes to `results/` (git-ignored).
Needs the `.env` of `docs/setup-inference.md`.

- Router: `router_examples()` returns the cases in the row format of `data/router/examples.jsonl`
  (all `heldout`, `source: synthetic`), so `src.router.evaluation.run_examples(router_examples(), config)`
  scores them too. Never use these texts as few-shots.
- Answer stage: compare the final behaviour with `expected_behaviour`, the calculator output with
  `expected_amounts`, the cited source IDs with `sources`, and run `check_answer(case, text)` for
  `must_include` / `must_not_include`. Report per guardrail ID as in `docs/guardrails.md` section 7.

Calculation rule used for the amounts (sources `bag-kostenbeteiligung`, `law-kvv-art-93-103-104`):
Franchise first, then 10 % Selbstbehalt on the rest, capped at CHF 700 per calendar year for
adults and CHF 350 for children up to 18.
