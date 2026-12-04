import pytest

from src.stt.audio import AudioError, decode, prepare
from src.stt.config import SAMPLE_RATE
from tests.conftest import wav_bytes


def test_decode_resamples_to_16k_mono():
    audio = decode(wav_bytes(2.0))
    assert abs(len(audio) / SAMPLE_RATE - 2.0) < 0.01


def test_rejects_empty_and_garbage():
    with pytest.raises(AudioError) as e:
        decode(b"")
    assert e.value.code == "empty_audio"
    with pytest.raises(AudioError) as e:
        decode(b"not audio at all")
    assert e.value.code == "unreadable_audio"


def test_rejects_silence_and_too_short():
    with pytest.raises(AudioError) as e:
        prepare(wav_bytes(3.0, amplitude=0.0), 0.5, 60)
    assert e.value.code == "too_short"
    with pytest.raises(AudioError):
        prepare(wav_bytes(0.3), 0.5, 60)


def test_cuts_long_audio():
    audio, duration = prepare(wav_bytes(5.0), 0.5, max_audio_s=2)
    assert abs(duration - 5.0) < 0.01
    assert len(audio) == 2 * SAMPLE_RATE


@pytest.mark.parametrize("args", [
    [],                                               # plain MP4, index at the end (needs seeking)
    ["-movflags", "frag_keyframe+empty_moov"],        # fragmented MP4 (Safari MediaRecorder)
])
def test_decodes_mp4_variants(tmp_path, args):
    import subprocess

    src = tmp_path / "in.wav"
    src.write_bytes(wav_bytes(2.0))
    out = tmp_path / "out.m4a"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-c:a", "aac", *args, str(out)], check=True)
    audio = decode(out.read_bytes())
    assert abs(len(audio) / SAMPLE_RATE - 2.0) < 0.1
