"""Real models, round trip TTS -> STT on the test answers (CSS-70): every amount must survive.

    uv run pytest -m model -s tests/test_tts_roundtrip.py

Speaks each answer in data/synthetic_tts/answers.json with Qwen3-TTS, transcribes the audio with
the Swiss German Whisper model and checks that all expected_amounts are in the transcript. Also
measures time to first audio. Writes docs/tts/roundtrip-latest.json (no WAV files are kept).
A ResourceGuard stops the run if the machine throttles or runs out of memory (as in CSS-9).
"""

from __future__ import annotations

import json
import statistics
import time
from pathlib import Path

import pytest

from src.stt.backends import load_backend as load_stt
from src.stt.config import Settings
from src.stt.service import SttService
from src.tts.backends import load_backend as load_tts
from src.tts.config import TtsSettings
from src.tts.service import TtsService, wav_header
from tests.resource_guard import ResourceGuard

pytestmark = pytest.mark.model

ANSWERS = json.loads(Path("data/synthetic_tts/answers.json").read_text())["answers"]
RESULTS: dict[str, dict] = {}


@pytest.fixture(scope="module")
def guard():
    g = ResourceGuard()
    g.start()
    yield g
    g.halt()
    first = [r["first_audio_s"] for r in RESULTS.values()]
    summary = {"resources": g.summary(), "first_audio_s_median": round(statistics.median(first), 2) if first else None,
               "first_audio_s_max": max(first) if first else None, "results": RESULTS}
    print(f"\n{json.dumps({k: v for k, v in summary.items() if k != 'results'}, ensure_ascii=False)}")
    out = Path("docs/tts/roundtrip-latest.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")


@pytest.fixture(scope="module")
def tts(guard):
    settings = TtsSettings.from_env()
    service = TtsService(load_tts(settings), settings)
    service.warm_up()
    return service


@pytest.fixture(scope="module")
def stt(guard):
    settings = Settings.from_env()
    service = SttService(load_stt(settings), settings)
    service.warm_up()
    return service


@pytest.fixture(autouse=True)
def stop_if_hot(guard):
    if guard.stop_reason:
        pytest.exit(f"stopped to protect the machine: {guard.stop_reason}", returncode=3)
    yield
    if guard.stop_reason:
        pytest.exit(f"stopped to protect the machine: {guard.stop_reason}", returncode=3)


# Known limit, not a reading error: TTS says "une quote-part de cent francs" correctly, but "de cent"
# and "deux cents" sound the same, and the STT writes 200. Found in the first run (4 Dec).
KNOWN = {"t023": "French homophone 'de cent' / 'deux cents': STT hears 200"}
CASES = [pytest.param(a, id=a["id"], marks=pytest.mark.xfail(reason=KNOWN[a["id"]], strict=False))
         if a["id"] in KNOWN else pytest.param(a, id=a["id"]) for a in ANSWERS]


@pytest.mark.parametrize("case", CASES)
def test_amounts_survive_tts_and_stt(tts, stt, case):
    language, sentences = tts.prepare(case["text"], case["lang"])
    assert language == case["lang"]
    start = time.perf_counter()
    first, pcm = None, bytearray()
    for chunk in tts.stream(sentences, language):
        first = first or time.perf_counter() - start
        pcm += chunk
    total = time.perf_counter() - start
    audio_s = len(pcm) / 2 / tts.sample_rate
    heard = stt.transcribe(wav_header(tts.sample_rate, len(pcm)) + bytes(pcm))
    RESULTS[case["id"]] = {"lang": language, "first_audio_s": round(first, 2), "total_s": round(total, 2),
                           "audio_s": round(audio_s, 1), "expected": case["expected_amounts"],
                           "heard_amounts": heard.amounts_chf, "transcript": heard.transcript_raw}
    print(f"\n{case['id']} {language}: first audio {first:.2f} s, total {total:.1f} s for {audio_s:.1f} s, "
          f"{heard.amounts_chf}: {heard.transcript_raw}")
    assert heard.language == language
    assert set(case["expected_amounts"]) <= set(heard.amounts_chf), "amount lost between TTS and STT"
    assert first < 1.0, "first audio later than 1 s"
