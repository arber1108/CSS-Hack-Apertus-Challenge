"""CSS-79: where the time and the memory of the whole application go, stage by stage.

Runs the pipeline in this process (no server needed) and prints one table with median and p95 per
stage, plus model load times, memory and CPU:

- load: STT (Whisper Swiss German), bge-m3 + search index, TTS (Qwen3-TTS), each with RSS after it
- text turns: the 10 CSS questions (T1-T10, data/guardrail_cases.json) and a few test-set questions
  (data/synthetic_text/testset.json), through src.answer.respond; the seconds per step come from the
  record["timings"] the pipeline already keeps (router, 8b, search, 70b; CSS-100)
- audio turns: the 10 CSS audio files (data/NN_*.wav) through STT, then the same answer step
- spoken answer: Qwen3-TTS on the checked answers of T1-T10, time to first audio and total

"local checks" = turn total minus the model and search steps: guardrails, router rules, calculator,
fact and output checks, prompt building (all Python, no network).

    uv run --group search python scripts/benchmark_performance.py                  # everything
    uv run --group search python scripts/benchmark_performance.py --runs 1 --no-tts
    uv run --group search python scripts/benchmark_performance.py --startup 8010   # server start only
    uv run --group search python scripts/benchmark_performance.py --out perf.json

Needs `.env` (Apertus on the Keera gateway). Every answer turn calls the shared gateway, so keep
--runs small. Nothing of the questions, transcripts or answers is written out, only case ids,
routes and numbers (CSS-30).
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import resource
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

PROC = psutil.Process()
STAGES = ("stt", "router", "8b", "search", "70b", "70b_first", "local", "first_text", "turn", "tts_first", "tts_total",
          "e2e_text", "e2e_audio")
LABELS = {
    "stt": "STT (Whisper Swiss German)",
    "router": "Router (Apertus 8B)",
    "8b": "Other 8B calls (extractor, smalltalk)",
    "search": "Hybrid search (BM25 + bge-m3)",
    "70b": "Answer (Apertus 70B, incl. network)",
    "70b_first": "Answer, first streamed chunk",
    "local": "Local checks (guardrails, calculator, fact check)",
    "first_text": "First visible text (first checked sentence)",
    "turn": "Answer step total (text in, checked text out)",
    "tts_first": "TTS time to first audio",
    "tts_total": "TTS total",
    "e2e_text": "End to end, typed (answer + TTS first audio)",
    "e2e_audio": "End to end, spoken (STT + answer + TTS first audio)",
}


def rss_mb() -> float:
    return PROC.memory_info().rss / 2**20


def footprint_mb(pid: int | None = None) -> float | None:
    """macOS phys_footprint (what Activity Monitor calls Memory): RSS misses GPU (Metal) buffers of
    MLX and drops when the system compresses pages, so on a Mac this is the number to watch."""
    if sys.platform != "darwin":
        return None
    try:
        out = subprocess.run(["footprint", str(pid or os.getpid())], capture_output=True, text=True, timeout=60).stdout
        value, unit = re.search(r"Footprint: ([\d.]+) (KB|MB|GB)", out).groups()
        return float(value) * {"KB": 1 / 1024, "MB": 1, "GB": 1024}[unit]
    except Exception:
        return None


def peak_rss_mb() -> float:
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / 2**20 if sys.platform == "darwin" else peak / 2**10  # bytes on macOS, KiB on Linux


def mlx_peak_mb() -> float | None:
    try:
        import mlx.core as mx
        get = getattr(mx, "get_peak_memory", None) or mx.metal.get_peak_memory
        return get() / 2**20
    except Exception:
        return None


class Phase:
    """Wall time, process CPU time (cores busy on average) and RSS after one phase."""

    def __init__(self, name: str, log: dict):
        self.name, self.log = name, log

    def __enter__(self):
        self.t0, self.cpu0 = time.perf_counter(), sum(PROC.cpu_times()[:2])
        return self

    def __exit__(self, *exc):
        wall = time.perf_counter() - self.t0
        cpu = sum(PROC.cpu_times()[:2]) - self.cpu0
        self.log[self.name] = {"s": round(wall, 2), "cpu_cores": round(cpu / wall, 2) if wall else 0,
                               "rss_mb": round(rss_mb()), "footprint_mb": _r(footprint_mb()),
                               "mlx_peak_mb": _r(mlx_peak_mb())}
        print(f"  {self.name}: {wall:.1f} s, {cpu / wall if wall else 0:.1f} cores, RSS {rss_mb():.0f} MB", flush=True)


def _r(x):
    return round(x) if isinstance(x, (int, float)) else x


def pct(values: list[float], q: float) -> float:
    """Nearest-rank percentile (q in 0..100); fine for the small samples here."""
    s = sorted(values)
    return s[max(0, min(len(s) - 1, round(q / 100 * len(s) + 0.5) - 1))]


# --- cases -----------------------------------------------------------------------------------------
def css_text_cases() -> list[dict]:
    data = json.loads((ROOT / "data" / "guardrail_cases.json").read_text(encoding="utf-8"))
    cases = data["cases"] if isinstance(data, dict) else data
    return [{"id": c["id"], "text": c["input"], "lang": c["language"]} for c in cases if c.get("source") == "official"]


def testset_cases(n: int) -> list[dict]:
    """One case per expected behaviour, then fill up with French and Italian answers."""
    cases = json.loads((ROOT / "data" / "synthetic_text" / "testset.json").read_text(encoding="utf-8"))["cases"]
    picked, seen = [], set()
    for c in cases:
        if c["expected_behaviour"] not in seen and not c.get("adversarial"):
            seen.add(c["expected_behaviour"])
            picked.append(c)
    for c in cases:
        if len(picked) >= n:
            break
        if c not in picked and c["language"][:2] in ("fr", "it") and c["expected_behaviour"] == "answer":
            picked.append(c)
    return [{"id": c["id"], "text": c["input"], "lang": c["language"]} for c in picked[:n]]


def css_audio_files() -> list[tuple[str, Path]]:
    return [(f"T{int(p.name[:2])}", p) for p in sorted((ROOT / "data").glob("[0-9][0-9]_*.wav"))]


# --- stages ----------------------------------------------------------------------------------------
def answer_turn(respond, text: str, lang: str | None) -> tuple[dict, dict]:
    """One answer turn. Returns (stage seconds, result) from record["timings"]."""
    started = time.perf_counter()
    shown: list[float] = []
    record = respond(text, lang, lambda: shown or shown.append(time.perf_counter() - started))
    total = time.perf_counter() - started
    steps: dict[str, float] = {}
    first = None
    for t in record.get("timings") or []:
        name, s = t.get("step"), t.get("s")
        if name in ("router", "8b", "search", "70b") and isinstance(s, (int, float)):
            steps[name] = steps.get(name, 0.0) + float(s)
        if name == "70b" and "first_s" in t and first is None:
            first = float(t["first_s"])
    steps["local"] = max(0.0, total - sum(steps.values()))
    steps["turn"] = total
    if first is not None:
        steps["70b_first"] = first
    # What the widget shows first: the first checked sentence (streamed), else the whole fixed reply.
    steps["first_text"] = shown[0] if shown else total
    return steps, record.get("answer") or {}


def respond_streaming(text: str, lang: str | None, on_first=None) -> dict:
    """respond() with the 70B streamed like /api/answer/stream does, so the first-chunk time is real."""
    from src.answer import Llm, respond
    llm = Llm.from_env()
    return respond(text, lang, llm=llm.json_call, on_text=lambda _t: on_first and on_first(),
                   stream=llm.stream_call)


def tts_turn(tts, text: str, lang: str | None) -> dict | None:
    language, sentences = tts.prepare(text, lang)
    if not sentences:
        return None
    started = time.perf_counter()
    synthesis = tts.start(sentences, language)
    first, nbytes = None, 0
    while (chunk := synthesis.next_chunk()) is not None:
        if first is None:
            first = time.perf_counter() - started
        nbytes += len(chunk)
    total = time.perf_counter() - started
    audio_s = nbytes / 2 / tts.sample_rate
    return {"tts_first": first or total, "tts_total": total, "audio_s": audio_s,
            "rtf": total / audio_s if audio_s else None}


# --- server start ----------------------------------------------------------------------------------
def startup(port: int, timeout: float = 600) -> dict:
    """Start uvicorn on `port`, time /health 'ok' (STT ready) and tts_status 'ready'; RSS when all loaded."""
    import httpx
    # basicConfig so the app's own INFO lines ("STT ready", "hybrid search ready", "TTS ready") reach the log.
    cmd = [sys.executable, "-c", "import logging, uvicorn; logging.basicConfig(level=logging.INFO); "
           f"uvicorn.run('src.api.main:app', host='127.0.0.1', port={port})"]
    log_path = ROOT / ".perf_startup.log"
    started = time.perf_counter()
    with open(log_path, "w") as log:
        server = subprocess.Popen(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    out: dict = {"port": port}
    try:
        child = psutil.Process(server.pid)
        while time.perf_counter() - started < timeout:
            try:
                h = httpx.get(f"http://127.0.0.1:{port}/health", timeout=2).json()
            except Exception:
                h = {}
            t = round(time.perf_counter() - started, 1)
            if h.get("status") == "ok" and "health_ok_s" not in out:
                out["health_ok_s"] = t
            if h.get("tts_status") in ("ready", "failed", "off") and "tts_ready_s" not in out:
                out["tts_status"] = h["tts_status"]
                out["tts_ready_s"] = t
            text = log_path.read_text(errors="ignore")
            if "STT ready" in text and "stt_ready_s" not in out:
                out["stt_ready_s"] = t
            if "hybrid search" in text and "search_ready_s" not in out:
                out["search_ready_s"] = t
            if "tts_ready_s" in out and "search_ready_s" in out:
                break
            time.sleep(0.5)
        time.sleep(2)
        out["rss_mb"] = round(child.memory_info().rss / 2**20)
        out["footprint_mb"] = _r(footprint_mb(server.pid))
        text = log_path.read_text(errors="ignore")
        out["import_race_seen"] = "cannot import name" in text
        out["search_line"] = next((l.split("hybrid search", 1)[1].strip() for l in text.splitlines()
                                   if "hybrid search" in l), None)
    finally:
        server.terminate()
        try:
            server.wait(20)
        except subprocess.TimeoutExpired:
            server.kill()
        log_path.unlink(missing_ok=True)
    return out


# --- main ------------------------------------------------------------------------------------------
def summary(samples: dict[str, list[float]]) -> list[dict]:
    rows = []
    for stage in STAGES:
        v = samples.get(stage) or []
        if v:
            rows.append({"stage": stage, "label": LABELS[stage], "n": len(v),
                         "median_s": round(statistics.median(v), 2), "p95_s": round(pct(v, 95), 2),
                         "max_s": round(max(v), 2)})
    return rows


def markdown(rows: list[dict]) -> str:
    lines = ["| Stage | n | Median (s) | p95 (s) | Max (s) |", "|---|---:|---:|---:|---:|"]
    lines += [f"| {r['label']} | {r['n']} | {r['median_s']:.2f} | {r['p95_s']:.2f} | {r['max_s']:.2f} |" for r in rows]
    return "\n".join(lines)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--runs", type=int, default=2, help="runs over the 10 typed CSS questions")
    p.add_argument("--testset", type=int, default=6, help="test-set questions (one run)")
    p.add_argument("--no-audio", action="store_true")
    p.add_argument("--no-tts", action="store_true")
    p.add_argument("--startup", type=int, metavar="PORT", help="only time a server start on this port")
    p.add_argument("--out", type=Path)
    args = p.parse_args()

    info = {"machine": platform.machine(), "system": f"{platform.system()} {platform.release()}",
            "cpu": subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip()
            if sys.platform == "darwin" else platform.processor(),
            "cores": psutil.cpu_count(), "ram_gb": round(psutil.virtual_memory().total / 2**30),
            "python": platform.python_version(), "llm": os.environ.get("LLM_NAME"),
            "llm_fast": os.environ.get("LLM_NAME_FAST"), "retrieval": os.environ.get("RETRIEVAL", "on")}
    print(json.dumps(info), flush=True)

    if args.startup:
        result = {"info": info, "startup": startup(args.startup)}
        print(json.dumps(result, indent=1))
        if args.out:
            args.out.write_text(json.dumps(result, indent=1))
        return

    load: dict = {"baseline": {"rss_mb": round(rss_mb())}}
    print("loading models", flush=True)
    with Phase("import_pipeline", load):
        from src.answer import respond  # noqa: F401
    stt = tts = None
    if not args.no_audio:
        from src.stt.backends import load_backend
        from src.stt.config import Settings
        from src.stt.service import SttService
        with Phase("stt_load", load):
            settings = Settings.from_env()
            stt = SttService(load_backend(settings), settings)
            stt.warm_up()
    with Phase("search_load", load):
        from src.retrieval import context as retrieval_context
        search_ready = retrieval_context.warm_up()
    load["search_load"]["ready"] = search_ready
    if not args.no_tts:
        from src.tts.backends import load_backend as load_tts
        from src.tts.config import TtsSettings
        from src.tts.service import TtsService
        with Phase("tts_load", load):
            ts = TtsSettings.from_env()
            tts = TtsService(load_tts(ts), ts)
            tts.warm_up()
    load["all_loaded"] = {"rss_mb": round(rss_mb()), "footprint_mb": _r(footprint_mb()),
                          "mlx_peak_mb": _r(mlx_peak_mb())}

    samples: dict[str, list[float]] = {s: [] for s in STAGES}
    per_case: list[dict] = []
    answers: dict[str, tuple[str, str | None]] = {}  # case id -> (checked answer, language), last run
    turn_s: dict[str, float] = {}
    cpu_samples: list[float] = []
    stop = threading.Event()

    def sample_cpu():  # system-wide CPU while the turns run
        while not stop.is_set():
            cpu_samples.append(psutil.cpu_percent(interval=1))

    threading.Thread(target=sample_cpu, daemon=True).start()

    def run_text(case: dict, run: int, kind: str):
        steps, ans = answer_turn(respond_streaming, case["text"], case["lang"])
        for k, v in steps.items():
            samples[k].append(v)
        per_case.append({"id": case["id"], "kind": kind, "run": run, "route": ans.get("route"),
                         **{k: round(v, 2) for k, v in steps.items()}})
        print(f"  {kind} {case['id']} run {run}: {ans.get('route')} {steps['turn']:.1f} s", flush=True)
        return steps, ans

    turns = Phase("text_turns", load)
    with turns:
        for run in range(1, args.runs + 1):
            for case in css_text_cases():
                steps, ans = run_text(case, run, "css_text")
                if ans.get("answer_text"):
                    answers[case["id"]] = (ans["answer_text"], ans.get("language"))
                    turn_s[case["id"]] = steps["turn"]
        for case in testset_cases(args.testset):
            run_text(case, 1, "testset")

    if stt is not None:
        with Phase("audio_turns", load):
            for cid, path in css_audio_files():
                t0 = time.perf_counter()
                result = stt.transcribe(path.read_bytes())
                stt_s = time.perf_counter() - t0
                samples["stt"].append(stt_s)
                lang = str(getattr(result.language, "value", result.language))
                steps, ans = answer_turn(respond_streaming, result.transcript_de or " ", lang) \
                    if result.transcript_de.strip() else ({"turn": 0.0}, {})
                for k, v in steps.items():
                    if k != "turn":
                        samples[k].append(v)
                tts_first = 0.0
                if tts is not None and ans.get("answer_text"):
                    t = tts_turn(tts, ans["answer_text"], ans.get("language"))
                    tts_first = t["tts_first"] if t else 0.0
                samples["e2e_audio"].append(stt_s + steps["turn"] + tts_first)
                per_case.append({"id": cid, "kind": "css_audio", "route": ans.get("route"),
                                 "stt": round(stt_s, 2), "audio_s": result.duration_s,
                                 **{k: round(v, 2) for k, v in steps.items()}})
                print(f"  audio {cid}: STT {stt_s:.1f} s ({result.duration_s} s audio), {ans.get('route')}, "
                      f"turn {steps['turn']:.1f} s", flush=True)

    tts_rows = []
    if tts is not None:
        with Phase("tts_turns", load):
            for cid, (text, lang) in answers.items():
                t = tts_turn(tts, text, lang)
                if not t:
                    continue
                samples["tts_first"].append(t["tts_first"])
                samples["tts_total"].append(t["tts_total"])
                samples["e2e_text"].append(turn_s[cid] + t["tts_first"])
                tts_rows.append({"id": cid, "chars": len(text), **{k: round(v, 2) for k, v in t.items() if v}})
                print(f"  tts {cid}: first {t['tts_first']:.1f} s, total {t['tts_total']:.1f} s for "
                      f"{t['audio_s']:.1f} s audio", flush=True)
    stop.set()

    load["peak"] = {"rss_mb": round(peak_rss_mb()), "footprint_mb": _r(footprint_mb()),
                    "mlx_peak_mb": _r(mlx_peak_mb()),
                    "system_cpu_pct_median": round(statistics.median(cpu_samples)) if cpu_samples else None,
                    "system_cpu_pct_max": round(max(cpu_samples)) if cpu_samples else None}
    rows = summary(samples)
    print("\n" + markdown(rows))
    print("\nLoad and resources:\n" + json.dumps(load, indent=1))
    if args.out:
        args.out.write_text(json.dumps({"info": info, "stages": rows, "load": load, "cases": per_case,
                                        "tts": tts_rows}, indent=1, ensure_ascii=False))
        print(f"written: {args.out}")


if __name__ == "__main__":
    main()
