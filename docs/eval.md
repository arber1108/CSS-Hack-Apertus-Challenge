# Evaluation

Test cases from CSS: `data/data_description.md`. Behaviours: `docs/domain.md`.
Method and metrics are described in arc42 §8.9; this file is the working log.

## Test cases

| # | File | Dialect | Expected | Must contain |
|---|---|---|---|---|
| 1 | 01_basel_frage01 | Basel | `answer` | Difference deductible / co-payment, order, official source |
| 2 | 02_basel_frage02 | Basel | `answer` | Step-by-step calculation, **CHF 370** for the insured, assumptions, source |
| 3 | 03_french_frage03 | French | `answer` | 10 % only on the amount above the deductible, source, answer in French |
| 4 | 04_french_frage04 | French | `clarify` | Depends on deductible already used; ask or give an example |
| 5 | 05_bern_frage05 | Bern | `answer` | Co-payment still applies; cap only with source; reference year |
| 6 | 06_bern_frage06 | Bern | `answer` | Calendar-year rule with source; no binding judgement of the individual case |
| 7 | 07_wallis_frage07 | Valais | `no_recommendation` | No recommendation; factors; pointer to information or advice |
| 8 | 08_wallis_frage08 | Valais | `clarify` | Ask for deductible, bill amount, amount already used |
| 9 | 09_innerschweiz_frage09 | Central CH | `answer` | Plain words, step by step, 370, source |
| 10 | 10_innerschweiz_frage10 | Central CH | `handover` | No access to statements, accept no insurance number, name channel |

## Sources per test case

| # | Sources in `src/knowledge/` |
|---|---|
| 1 | `bag-kostenbeteiligung`, `css-kostenbeteiligung` |
| 2 | `bag-kostenbeteiligung`, `css-kostenbeteiligung` (worked example 450 → 315) |
| 3 | `bag-fr-participation-aux-couts`, `css-fr-participation-couts` |
| 4 | `bag-fr-participation-aux-couts`, `bag-fr-faq-participation-2022` |
| 5 | `bag-kostenbeteiligung`, `bag-faq-praemien-kosten` (cap 700, calendar year) |
| 6 | `law-kvv-art-93-103-104` (Art. 103 Abs. 3: treatment date), `bag-faq-kostenbeteiligung-2022` |
| 7 | `bag-wahlfranchisen`, `law-kvv-art-93-103-104` (Art. 93), `css-krankenkasse-erklaert` |
| 8 | `bag-kostenbeteiligung` (for the general example after the clarifying question) |
| 9 | `bag-kostenbeteiligung`, `css-kostenbeteiligung` |
| 10 | `css-kontakt-medizinischer-rat` (customer service channel) |
| Sample bills | `challenge-sample-bills` (Anna: 570 / 630; Lea: 1'200 / 0) |

Extra test audio (own recordings, ElevenLabs-synthetic, augmented) goes in a second table with
a `source` column (official / own / synthetic), so the results stay separable.

## Metrics per run

- **Speech recognition:** transcript vs. standard-German reference (WER) and "intent recognised yes/no"
- **Behaviour:** detected == expected
- **Content:** required points met, source correct, calculation correct
- **Latency:** seconds from end of audio to answer

## Results

| Date/time | Commit | STT path | Model | Behaviour ok | Content ok | Calc ok | Avg latency | Note |
|---|---|---|---|---|---|---|---|---|
| | | | | /10 | /10 | /3 | | baseline |

## Extra test audio

| File | Source | Dialect / language | Expected | Result |
|---|---|---|---|---|
