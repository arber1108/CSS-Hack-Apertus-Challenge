"""Audio to answer eval: STT quality (WER, amounts) and end to end behaviour on test audio.

Runs the project's Whisper STT (src/stt) on audio files, compares the transcript with the
spoken reference text, then feeds the transcript through the answer step (src/answer) and
checks the behaviour. Cases:

- the 10 CSS files `data/NN_*.wav` (reference = scripted question, so WER is approximate for dialects)
- synthetic ElevenLabs files `data/synthetic_audio/<id>.<ext>` for the voicelines in
  `data/synthetic_audio/voicelines_synthetic.md` (SYN-DE-01 -> synthetic_de_01.mp3, any ffmpeg format)
- extra files listed in a JSON manifest (`--manifest`), e.g. dialect and Italian audio:
  [{"id": "SYN-IT-01", "audio": "data/synthetic_audio/synthetic_it_01.mp3", "language": "it",
    "reference": "...", "expected_behaviour": "answer"}]

ElevenLabs is only used to make test audio, never at runtime.

    uv run python -m src.audio_eval --stt-only --out audio_stt.json   # STT only, no Apertus key needed
    uv run python -m src.audio_eval --transcripts audio_stt.json      # answer step on saved transcripts
    uv run python -m src.audio_eval                                   # both
"""

from __future__ import annotations

import argparse
import json
import re
import time
from collections import defaultdict
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from src.answer_eval import official_cases, score
from src.guardrails import behaviour_of
from src.stt.amounts import extract_amounts

DATA = Path("data")
SYNTHETIC = DATA / "synthetic_audio"
AUDIO_EXT = (".wav", ".mp3", ".mp4", ".m4a", ".ogg", ".flac", ".webm")

_SYN_HEADING = re.compile(r"^### (SYN-[A-Z]+-\d+) · .+? · `(\w+)`\s*\n+\*\*Sprechtext:\*\* (.+)$", re.M)
_LANG = {"DE": "de", "EDGE": "de", "FR": "fr", "IT": "it"}


def _find_audio(stem: str, folder: Path) -> Path | None:
    for ext in AUDIO_EXT:
        if (path := folder / f"{stem}{ext}").exists():
            return path
    return None


def synthetic_audio_cases() -> list[dict[str, Any]]:
    """Voicelines that have an audio file. SYN-EDGE-10/11 are French although the id says EDGE."""
    text = (SYNTHETIC / "voicelines_synthetic.md").read_text(encoding="utf-8")
    cases = []
    for sid, behaviour, spoken in _SYN_HEADING.findall(text):
        audio = _find_audio("synthetic_" + sid[4:].lower().replace("-", "_"), SYNTHETIC)
        if audio is None:
            continue
        kind = sid.split("-")[1]
        language = "fr" if sid in ("SYN-EDGE-10", "SYN-EDGE-11") else _LANG.get(kind, "de")
        cases.append({"id": sid, "audio": audio, "language": language, "reference": spoken.strip(),
                      "expected_behaviour": behaviour, "set": "synthetic_audio"})
    return cases


def official_audio_cases() -> list[dict[str, Any]]:
    cases = []
    for case in official_cases():
        number = int(case["id"][1:])
        audio = next(iter(sorted(DATA.glob(f"{number:02d}_*.wav"))), None)
        if audio:
            cases.append({**case, "audio": audio, "reference": case["input"], "set": "official_audio",
                          "case": case})
    return cases


def manifest_cases(path: Path) -> list[dict[str, Any]]:
    return [{**c, "audio": Path(c["audio"]), "set": c.get("set", "extra_audio")}
            for c in json.loads(path.read_text(encoding="utf-8"))]


# ---------------------------------------------------------------- scoring

_DIGIT_GROUP = re.compile(r"(?<=\d)[’'`.](?=\d{3}\b)")


def normalise(text: str) -> str:
    text = _DIGIT_GROUP.sub("", text.lower().replace("’", "'"))
    text = re.sub(r"[^\w\s]", " ", text.replace("'", " "))
    return re.sub(r"\s+", " ", text).strip()


def wer(reference: str, hypothesis: str) -> float:
    import jiwer

    return float(jiwer.wer(normalise(reference), normalise(hypothesis) or "<empty>"))


def stt_score(case: dict, transcript: str) -> dict:
    """WER plus whether the CHF amounts survived (words and digits count the same)."""
    want, got = extract_amounts(case["reference"]), extract_amounts(transcript)
    return {"wer": round(wer(case["reference"], transcript), 3), "amounts_expected": want,
            "amounts_found": got, "amounts_ok": sorted(want) == sorted(got)}


def answer_score(case: dict, transcript: str, record: dict | None) -> dict:
    """Official files use the full answer_eval scoring, others only the behaviour."""
    if case.get("case"):
        result = score({**case["case"], "input": transcript}, record)
        return {"behaviour": result["behaviour"], "behaviour_ok": result["behaviour_ok"],
                "passed": result["passed"], "failures": [*result["text_failures"], *result["amount_failures"]]}
    if record is None:
        return {"behaviour": None, "behaviour_ok": False, "passed": False, "failures": ["no answer"]}
    answer = record.get("answer") if isinstance(record.get("answer"), dict) else record
    behaviour = behaviour_of(answer)
    ok = behaviour == case["expected_behaviour"]
    return {"behaviour": behaviour, "behaviour_ok": ok, "passed": ok, "failures": []}


# ---------------------------------------------------------------- running

def transcribe_all(cases: Sequence[dict], log: Callable[[str], None] = print) -> dict[str, dict]:
    from src.stt import Settings, SttService
    from src.stt.backends import load_backend

    settings = Settings.from_env()
    service = SttService(load_backend(settings), settings)
    service.warm_up()
    out = {}
    for case in cases:
        try:
            result = service.transcribe(Path(case["audio"]).read_bytes())
            out[case["id"]] = {"transcript": result.transcript_de, "language": result.language,
                               "confidence": result.confidence, "needs_repeat": result.needs_repeat,
                               "needs_confirmation": result.needs_confirmation,
                               "latency_ms": result.latency_ms, "duration_s": result.duration_s}
        except Exception as error:  # noqa: BLE001 - one bad file must not stop the run
            out[case["id"]] = {"transcript": "", "language": None, "error": str(error)}
        s = stt_score(case, out[case["id"]]["transcript"])
        log(f"  {case['id']:<12} WER {s['wer']:.2f} amounts {'ok' if s['amounts_ok'] else 'WRONG'} "
            f"[{out[case['id']]['language']}] {out[case['id']]['transcript'][:90]}")
    return out


def run_answers(cases: Sequence[dict], stt: dict[str, dict], respond: Callable[..., dict],
                log: Callable[[str], None] = print) -> dict[str, dict]:
    out = {}
    for case in cases:
        heard = stt.get(case["id"], {})
        transcript = heard.get("transcript", "")
        started = time.perf_counter()
        record, error = None, None
        if transcript:
            try:
                record = respond(transcript, heard.get("language") or case.get("language"))
            except Exception as e:  # noqa: BLE001
                error = str(e)
        scored = answer_score(case, transcript, record)
        scored.update(seconds=round(time.perf_counter() - started, 1), error=error, record=record)
        out[case["id"]] = scored
        log(f"  {case['id']:<12} {'ok  ' if scored['passed'] else 'FAIL'} expected {case['expected_behaviour']}, "
            f"got {scored['behaviour']} {scored['seconds']}s {error or ''}")
    return out


def to_markdown(cases: Sequence[dict], stt: dict[str, dict], answers: dict[str, dict] | None) -> str:
    lines = ["| Case | Language | Expected | WER | Amounts | Heard behaviour | Result |", "|---|---|---|---|---|---|---|"]
    by_set: dict[str, list[float]] = defaultdict(list)
    for case in cases:
        s = stt_score(case, stt.get(case["id"], {}).get("transcript", ""))
        by_set[case["set"]].append(s["wer"])
        a = (answers or {}).get(case["id"])
        lines.append(f"| {case['id']} | {case.get('language') or ''} | `{case['expected_behaviour']}` | {s['wer']:.2f} | "
                     f"{'ok' if s['amounts_ok'] else 'wrong'} | {a['behaviour'] if a else '-'} | "
                     f"{('pass' if a['passed'] else 'FAIL') if a else '-'} |")
    lines.append("")
    for name, values in by_set.items():
        lines.append(f"Mean WER {name}: {sum(values) / len(values):.2f} over {len(values)} files")
    if answers:
        passed = sum(a["passed"] for a in answers.values())
        lines.append(f"End to end: {passed}/{len(answers)} behaviours correct")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--set", choices=("all", "official", "synthetic", "extra"), default="all")
    parser.add_argument("--manifest", type=Path, help="JSON list of extra audio cases (see module doc)")
    parser.add_argument("--stt-only", action="store_true", help="only transcribe and score the STT")
    parser.add_argument("--transcripts", type=Path, help="reuse transcripts saved with --out (skips STT)")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--out", type=Path, help="write transcripts, scores and records as JSON")
    args = parser.parse_args(argv)

    cases: list[dict] = []
    if args.set in ("all", "official"):
        cases += official_audio_cases()
    if args.set in ("all", "synthetic"):
        cases += synthetic_audio_cases()
    if args.manifest and args.set in ("all", "extra"):
        cases += manifest_cases(args.manifest)
    cases = cases[: args.limit]
    print(f"{len(cases)} audio cases")

    if args.transcripts:
        stt = json.loads(args.transcripts.read_text(encoding="utf-8"))["stt"]
    else:
        stt = transcribe_all(cases)
    answers = None
    if not args.stt_only:
        from src.answer import respond_for_eval

        answers = run_answers(cases, stt, respond_for_eval)
    print()
    print(to_markdown(cases, stt, answers))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        payload = {"stt": stt, "answers": answers,
                   "scores": {c["id"]: stt_score(c, stt.get(c["id"], {}).get("transcript", "")) for c in cases}}
        args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
