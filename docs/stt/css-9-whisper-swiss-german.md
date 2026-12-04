# CSS-9: Swiss German Whisper on the 10 CSS test files

- **Model:** `gcoli/whisper-large-v3-swiss-german-mit-mlx-q8`, the 8-bit MLX build of
  `gcoli/whisper-large-v3-swiss-german-mit` (MIT, open weights). Weights checked against the
  repo's `SHA256SUMS`, kept outside the repo.
- **Runtime:** mlx-whisper 0.4.3, local on an Apple M2 Pro (32 GB), greedy decoding, temperature 0,
  `language="de"` for the dialect files, `language="fr"` and auto-detect for 03/04.
- **Run:** `uv run scripts/stt_eval_whisper_sg.py --model <local copy> --model-id gcoli/whisper-large-v3-swiss-german-mit-mlx-q8 --write-txt`
- **Raw results:** `css-9-whisper-swiss-german.json`. Model output also sits in each `data/NN_*.txt`
  as a separate "Modell-Transkript" block; the Swiss German reference field is left empty for
  hand-typed references.
- **Date:** 2026-12-04.

## Result in one line

Usable for the voicebot. All ten files keep the meaning that the router needs (topic, key terms,
personal-data request, recommendation request), at about 1.5 s per question. Two issues to handle
downstream: numbers sometimes come out as words ("dreihundert Franken"), and file 01 has one
meaning-changing error.

## Per file

| # | Dialect | Audio | Latency | Key terms | CHF amounts | Notes |
|---|---|---|---|---|---|---|
| 01 | Basel | 23.0 s | 1.58 s | Franchise, Selbstbehalt ok | none in audio | "Grüezi" became "Guten Abend"; "nicht ganz verstehe" became "er hat gesagt, ich habe ganz verstanden" (negation lost). The question itself is intact. |
| 02 | Basel | 24.0 s | 1.71 s | Franchise ok | 300 and 1000 present but as words ("dreihundert", "eintausend") | "wie viel die Versicherung übernimmt" became "wie viel Tätversicherung übernehme ich". Calculator needs number words parsed. |
| 03 | French | 35.2 s | 1.53 s | franchise, quote-part ok | 10 % ok | Near verbatim. Same output with `fr` and auto-detect (detected `fr`). |
| 04 | French | 25.3 s | 1.53 s | franchise ok | 200 francs ok | Near verbatim, small slip "prend d'elle" for "prend-elle". |
| 05 | Bern | 16.5 s | 1.50 s | Franchise, Selbstbehalt ok | none | "Franchisen" plural, otherwise clean. Annual cap question intact. |
| 06 | Bern | 20.1 s | 1.59 s | Franchise, Dezember, Januar ok | none | Clean. |
| 07 | Wallis | 19.8 s | 1.35 s | Franchise, "empfehlen" ok | none | Clean. Recommendation request is clear, so `no_recommendation` can trigger. |
| 08 | Wallis | 18.4 s | 1.26 s | Franchise, Selbstbehalt, Rechnung ok | none | Clean. Vague request kept, so `clarify` can trigger. |
| 09 | Innerschweiz | 17.0 s | 1.52 s | Franchise, Rechnung ok | 1'000 as digits, 300 as "dreihundert" | Mixed number formats in one sentence. |
| 10 | Innerschweiz | 13.7 s | 1.34 s | Versichertennummer, Rechnung, CSS ok | none | "das CSS" for "die CSS". The personal-data offer comes through clearly, so the PII guardrail can trigger `handover`. |

Latency excludes the one-off model load and warm-up (7.0 s on first call). Real-time factor 0.04 to 0.10,
so 10 to 25 times faster than real time.

## Resources (sampled every second during the run)

| Metric | Value |
|---|---|
| Process CPU | avg 36 %, max 69 % (most work runs on the GPU) |
| Process RAM | max 1.9 GB |
| System RAM used | max 67 % |
| Memory pressure | normal throughout |
| Thermal | no warning, CPU speed limit 100 % throughout |
| Stopped early | no |

Safety stop in the script: any thermal warning or speed limit below 100 %, memory pressure "warn"
or 90 % RAM use.

## Accuracy

Not measured yet. The `.txt` reference fields are empty; WER needs hand-typed verbatim references.
The JSON has `approx_wer_vs_script` (0.08 to 0.32) against the scripted Standard German / French
text in `data_description.md`, but the speakers spoke dialect and did not read the script word for
word, so treat it as a rough indicator only. Proper comparison follows once references exist.

## Consequences for the pipeline

1. Normalise number words to digits before the calculator ("dreihundert" -> 300, "eintausend" -> 1000).
2. Do not trust politeness or filler words; the router should work on the key terms, which came
   through in every file.
3. French works with the same model, so one STT model can cover DE and FR here. Italian is untested.
