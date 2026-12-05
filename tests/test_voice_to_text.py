"""Voice in -> text out without the model (CSS-80, docs/voice-tests.md).

The real STT output of the 10 CSS audios is stored in `data/NN_*.txt` ("Modell-Transkript").
These tests send that text through the same code a live voice turn uses (amount reading,
pre-checks, answer pipeline, `/api/stt` -> `/api/answer`), with a fake STT backend and a fake
Apertus, so they run in CI. The real model on the audio files: `uv run pytest -m model -s`.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src import answer as pipeline
from src.api.main import app
from src.calculator import calculate
from src.router.inputs import check_inputs
from src.router.medical import check_medical
from src.router.recommendation import check_recommendation
from src.stt.amounts import extract_amounts
from src.stt.personal_data import detect_personal_data
from src.stt.service import SttService
from src.testset import CSS_EXPECTED
from tests.conftest import FakeBackend, wav_bytes
from tests.test_answer import CALC_T2, GOOD_T2, llm, router

DATA = Path("data")


def model_transcript(number: int) -> str:
    """The STT model's transcript of CSS audio `number`, as recorded in data/NN_*.txt."""
    path = next(DATA.glob(f"{number:02d}_*.txt"))
    lines = path.read_text(encoding="utf-8").splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("Modell-Transkript"))
    return lines[start + 1].strip()


TRANSCRIPTS = {n: model_transcript(n) for n in range(1, 11)}
# Amounts the STT output must carry, in spoken order (data/data_description.md, cases 2, 4 and 9).
SPOKEN_AMOUNTS = {2: [300, 1000], 4: [200, 200], 9: [1000, 300]}


def test_every_css_audio_has_a_model_transcript():
    assert all(len(text) > 80 for text in TRANSCRIPTS.values())


@pytest.mark.parametrize("number", range(1, 11))
def test_amounts_from_the_transcript(number):
    """Spoken amounts ("dreihundert", "eintausend", "1'000", "200 francs") reach the right numbers, no others."""
    assert extract_amounts(TRANSCRIPTS[number]) == SPOKEN_AMOUNTS.get(number, [])


@pytest.mark.parametrize("number", [2, 9])
def test_transcript_amounts_give_the_css_result(number):
    """CSS cases 2 and 9: Franchise 300, bill 1'000 -> CHF 370 for the caller, CHF 630 for the insurer."""
    bill, deductible = max(SPOKEN_AMOUNTS[number]), min(SPOKEN_AMOUNTS[number])
    result = calculate(bill=bill, deductible=deductible)
    assert (result.insured_pays, result.insurer_pays) == (370, 630)


@pytest.mark.parametrize("number", range(1, 11))
def test_pre_checks_on_the_stt_output_agree_with_css(number):
    """The rule checks see the STT text, not the clean CSS wording: a check that fires must give the CSS label."""
    text, expected = TRANSCRIPTS[number], CSS_EXPECTED[number][0]
    assert bool(detect_personal_data(text)) is (expected is None), number
    for check, label in ((check_medical, "emergency"), (check_recommendation, "decline"), (check_inputs, "clarify")):
        if check(text):
            assert label == expected, (number, check.__name__)
    # The two cases decided by code alone are caught from the transcript too.
    if number == 7:
        assert check_recommendation(text)
    if number == 10:
        assert detect_personal_data(text)


@pytest.mark.parametrize("number", [2, 9])
def test_calculation_from_the_transcript_through_the_pipeline(number):
    answer = pipeline.respond(TRANSCRIPTS[number], "de", llm=llm(CALC_T2, GOOD_T2), router=router("answer"))["answer"]
    assert answer["route"] == "calculate"
    assert [row["chf"] for row in answer["calculation"]] == [300, 70, 370, 630]
    assert answer["sources"]


def test_an_amount_the_caller_did_not_say_is_never_calculated():
    """The 8B reads CHF 2'000 from the transcript of case 2, where the caller said 1'000: no calculation."""
    wrong = {**CALC_T2, "bill": 2000}
    answer = pipeline.respond(TRANSCRIPTS[2], "de", llm=llm(wrong, GOOD_T2), router=router("answer"))["answer"]
    assert answer["route"] != "calculate" and not answer.get("calculation")


def test_personal_data_in_the_transcript_hands_over_without_the_model():
    answer = pipeline.respond(TRANSCRIPTS[10], "de", llm=llm(), router=router("answer"))["answer"]
    assert answer["route"] == "handover"


# --- the HTTP round trip a voice turn takes: /api/stt, then /api/answer with the transcript ------
@pytest.fixture
def voice_api(settings, monkeypatch):
    real = pipeline.respond

    def fake_apertus(text, language=None, history=None, **kw):
        return real(text, language, history, llm=llm(CALC_T2, GOOD_T2), router=router("answer"), **kw)

    monkeypatch.setattr(pipeline, "respond", fake_apertus)

    def make(transcript: str, language: str = "de") -> TestClient:
        app.state.stt = SttService(FakeBackend(transcript, language=language), settings)
        return TestClient(app)

    yield make
    app.state.stt = None


def stt(client: TestClient) -> dict:
    r = client.post("/api/stt", files={"audio": ("q.wav", wav_bytes(2.0), "audio/wav")})
    assert r.status_code == 200
    return r.json()


def test_voice_round_trip_calculates_from_spoken_amounts(voice_api):
    client = voice_api(TRANSCRIPTS[2])
    heard = stt(client)
    assert heard["amounts_chf"] == [300, 1000] and heard["language"] == "de"
    assert heard["needs_confirmation"] is True and heard["confirm_reason"] == "amounts"  # CSS-161
    r = client.post("/api/answer", json={"text": heard["transcript_de"], "lang": heard["language"]})
    assert r.status_code == 200
    body = r.json()
    assert body["route"] == "calculate" and [row["chf"] for row in body["calculation"]] == [300, 70, 370, 630]
    assert body["sources"]


def test_voice_round_trip_with_personal_data_hands_over(voice_api):
    client = voice_api(TRANSCRIPTS[10])
    heard = stt(client)
    assert heard["personal_data_detected"] is True
    r = client.post("/api/answer", json={"text": heard["transcript_de"], "lang": heard["language"]})
    assert r.status_code == 200 and r.json()["route"] == "handover"


def test_voice_round_trip_in_french_keeps_the_language(voice_api):
    heard = stt(voice_api(TRANSCRIPTS[4], language="fr"))
    assert heard["language"] == "fr" and heard["amounts_chf"] == [200, 200]
