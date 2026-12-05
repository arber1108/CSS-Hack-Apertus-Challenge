# Voice in, text out: what is tested (CSS-80)

Check of the tests for the path spoken question → transcript → answer text, 5 Dec 2026.
Results of the runs are in [eval.md](eval.md); this page lists what each test covers.

## Where the tests run

| Test | What it checks | Runs in |
|---|---|---|
| `tests/test_audio.py` | decoding (WAV, MP3, MP4 variants), resampling to 16 kHz, empty, garbage, silence, too short, long audio cut | CI |
| `tests/test_api.py`, `tests/test_api_robustness.py` | `/api/stt` contract, low confidence asks to repeat, other language, English, silence 422, upload limit, wrong content type, backend down 503, subtitle hallucination dropped | CI (fake STT) |
| `tests/test_stt_confirmation.py`, `tests/test_stt_repeats.py`, `tests/test_stt_backend.py` | confirm amounts or repeat (CSS-161), word loops cut, token budget, language detection | CI (fake STT) |
| `tests/test_amounts.py` | spoken amounts in DE, Swiss German, FR, IT (words and digits); "10 %", years, months are not amounts | CI |
| `tests/test_audio_eval.py` | WER, amount scoring and case loading of `src.audio_eval` | CI |
| **`tests/test_voice_to_text.py` (new)** | the recorded STT output of all 10 CSS audios through the live code: amounts, CSS result 370 / 630, pre-checks agree with the CSS label, pipeline calculation, a made-up amount is never calculated, personal data hands over, `/api/stt` → `/api/answer` round trip in DE and FR | CI (fake STT, fake Apertus) |
| `tests/test_model_on_testset.py` | real STT model on the 10 CSS audios: transcript, language, amounts of cases 2, 4, 9 | Mac or a machine with the model (`-m model`) |
| `tests/test_tts_roundtrip.py` | Qwen3-TTS → STT, amounts survive | Mac (`-m model`) |
| `src.audio_eval` | STT WER and amounts, then route and answer checks end to end (T1–T10 + ElevenLabs files) | Mac + Apertus gateway |

## Covered

- All 10 CSS audios (Basel, Bern, Wallis, Innerschweiz, French): STT with the model, and since CSS-80 also their
  recorded transcripts in CI.
- Labels from audio: answer (1, 2, 3, 5, 6, 9), clarify (4, 8), decline (7), handover for personal data (10).
- Amounts: words and digits in DE, Swiss German, FR, IT; the result CHF 370 / 630 of cases 2 and 9.
- Robustness: silence, too short, empty, garbage, wrong content type, too large, long audio, backend down,
  low confidence, unsupported language.
- Checks per test: transcript, language, amounts, label, calculation rows, sources (pipeline and round trip).

## Missing

- **Emergency from audio:** no audio file with an emergency or medical question. SYN-DE-07 is written in
  `data/synthetic_audio/voicelines_synthetic.md` but not recorded.
- **Italian and English audio:** STT is tested with a fake backend only; no recorded IT or EN file.
- **Noisy clips:** no file with background noise; only silence and a pure tone are tested.
- **Dialects outside the CSS set** (Zurich, St. Gallen, Graubünden): no audio.
- Of the 18 synthetic voice lines, 5 are recorded (`SYN-DE-01`, `SYN-EDGE-01/02/06/07`).
- Answer language and guardrail results from audio are checked only in `src.audio_eval` (needs the gateway).

## Duplicates

- `tests/test_api.py::test_silence_gets_user_message` and the silence row of
  `tests/test_api_robustness.py::test_stt_input_fails_cleanly` check the same 422; both are kept, they are cheap.
- `tests/test_amounts.py` holds three lines of real model output from cases 2, 4 and 9; the new file reads the
  whole transcript files instead. Both stay: the first pins the parser, the second the recorded data.
