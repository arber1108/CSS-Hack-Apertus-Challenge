"""Real model on the 10 CSS test audios: stage-1 acceptance criteria S1, S2, S5, S6.

    STT_MODEL=~/models/whisper-sg-mit-mlx-q8 uv run pytest -m model -s

Uses the backend the service would pick (MLX on Apple Silicon, faster-whisper elsewhere).
A ResourceGuard stops the run if the machine throttles or runs out of memory.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.stt.backends import load_backend
from src.stt.config import Settings
from src.stt.service import SttService
from tests.resource_guard import ResourceGuard

pytestmark = pytest.mark.model

DATA = Path("data")
FILES = sorted(DATA.glob("[0-9][0-9]_*.mp3"))
# S2: amounts each file must contain (from data/data_description.md)
AMOUNTS = {"02": {300, 1000}, "04": {200}, "09": {300, 1000}}
RESULTS: dict[str, dict] = {}


@pytest.fixture(scope="module")
def guard():
    g = ResourceGuard()
    g.start()
    yield g
    g.halt()
    print(f"\nresources: {g.summary()}")
    out = Path("docs/stt/testset-latest.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"resources": g.summary(), "results": RESULTS}, ensure_ascii=False, indent=2))


@pytest.fixture(scope="module")
def stt(guard):
    settings = Settings.from_env()
    service = SttService(load_backend(settings), settings)
    service.warm_up()
    return service


@pytest.fixture(autouse=True)
def stop_if_hot(guard):
    if guard.stop_reason:
        pytest.exit(f"stopped to protect the machine: {guard.stop_reason}", returncode=3)
    yield
    if guard.stop_reason:
        pytest.exit(f"stopped to protect the machine: {guard.stop_reason}", returncode=3)


@pytest.mark.parametrize("path", FILES, ids=[f.stem for f in FILES])
def test_testset_file(stt, path):
    num, dialect = path.stem[:2], path.stem.split("_")[1]
    r = stt.transcribe(path.read_bytes())
    RESULTS[path.name] = r.model_dump()
    print(f"\n{path.name}: {r.latency_ms} ms, conf {r.confidence}, {r.language}, {r.amounts_chf}: {r.transcript_raw}")

    assert r.transcript_raw, "S1: empty transcript"
    assert not r.needs_repeat
    assert r.language == ("fr" if dialect == "french" else "de")
    assert AMOUNTS.get(num, set()) <= set(r.amounts_chf), "S2: amount missing"
    assert r.personal_data_detected == (num == "10"), "S5: personal-data flag"
    assert r.latency_ms <= 3000 * max(1.0, r.duration_s / 20), "S6: too slow"
