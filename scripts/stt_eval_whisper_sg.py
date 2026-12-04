# /// script
# requires-python = ">=3.11,<3.13"
# dependencies = ["mlx-whisper>=0.4.3", "jiwer>=3.0", "psutil>=5.9"]
# ///
"""CSS-9: test a Swiss German Whisper model on the 10 CSS test files in data/.

Default model: gcoli/whisper-large-v3-swiss-german-mit-mlx-q8 (MIT, 8-bit MLX build of
gcoli/whisper-large-v3-swiss-german-mit). Runs locally on Apple Silicon via mlx-whisper.
Weights are downloaded to the Hugging Face cache, never into the repo.

Run from the repo root:
    uv run scripts/stt_eval_whisper_sg.py
    uv run scripts/stt_eval_whisper_sg.py --write-txt   # also add the output to data/NN_*.txt
    uv run scripts/stt_eval_whisper_sg.py --model ~/models/whisper-sg-mit-mlx-q8   # local copy

The script watches CPU, RAM, memory pressure and the macOS thermal state while it runs and
stops early if the Mac throttles, reports a thermal warning, reaches memory pressure 'warn'
or uses 90 % of RAM.

Writes docs/stt/css-9-whisper-swiss-german.json and .md.

Rough WER: data/data_description.md has the scripted question text (Standard German, or French
for 03/04). Speakers spoke dialect, so this is only an approximation; proper WER needs
hand-typed references of what was actually said.
"""

from __future__ import annotations

import argparse
import json
import platform
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import jiwer
import mlx_whisper
import psutil

DATA = Path("data")
OUT = Path("docs/stt")
MODEL = "gcoli/whisper-large-v3-swiss-german-mit-mlx-q8"
TXT_MARKER = "Transkript (genauer Wortlaut auf Schweizerdeutsch, bitte ausfuellen):"
MODEL_LABEL = "Modell-Transkript"

# What each file must carry through STT for the bot to behave correctly.
CHECKS: dict[str, dict[str, list[str]]] = {
    "01": {"terms": ["franchise", "selbstbehalt"], "amounts": []},
    "02": {"terms": ["franchise"], "amounts": ["300", "1000"]},
    "03": {"terms": ["franchise", "quote-part|selbstbehalt"], "amounts": ["10|dix"]},
    "04": {"terms": ["franchise"], "amounts": ["200"]},
    "05": {"terms": ["franchise", "selbstbehalt"], "amounts": []},
    "06": {"terms": ["franchise", "dezember", "januar"], "amounts": []},
    "07": {"terms": ["franchise", "empfehlen"], "amounts": []},
    "08": {"terms": ["franchise", "selbstbehalt", "rechnung"], "amounts": []},
    "09": {"terms": ["franchise", "rechnung"], "amounts": ["300", "1000"]},
    "10": {"terms": ["versichertennummer", "rechnung", "css"], "amounts": []},
}


def references() -> dict[str, dict[str, str]]:
    """Scripted question text per file id from data_description.md (DE and, if present, FR)."""
    text = (DATA / "data_description.md").read_text(encoding="utf-8")
    refs: dict[str, dict[str, str]] = {}
    for block in re.split(r"\n## ", text)[1:]:
        num = f"{int(block.split('.', 1)[0]):02d}"
        r: dict[str, str] = {}
        for label, key in (("Kundenfrage:", "de"), ("Kundenfrage (DE):", "de"), ("Kundenfrage (FR):", "fr")):
            m = re.search(re.escape(label) + r"\*\*\s*„(.+?)“", block, re.S)
            if m:
                r[key] = m.group(1)
        refs[num] = r
    return refs


def norm(s: str) -> str:
    s = s.lower().replace("’", "").replace("'", " ")
    s = re.sub(r"(\d)[ .](?=\d{3}\b)", r"\1", s)  # 1 000 / 1.000 -> 1000
    s = re.sub(r"[^\w\s-]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def hit(pattern: str, text: str) -> bool:
    t = norm(text)
    return any(alt in t for alt in pattern.split("|"))


def duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(out.stdout.strip())


def run(path: Path, model: str, language: str | None) -> tuple[str, str, float]:
    t0 = time.perf_counter()
    r = mlx_whisper.transcribe(str(path), path_or_hf_repo=model, language=language,
                               temperature=0.0, condition_on_previous_text=False)
    return r["text"].strip(), r.get("language", language or "?"), time.perf_counter() - t0


def write_txt(mp3: Path, text: str, model: str) -> None:
    """Add the model output as its own labelled block above the dialect field.

    The dialect field (TXT_MARKER) is for a hand-typed verbatim reference and stays untouched.
    Re-running replaces the previous model block.
    """
    txt = mp3.with_suffix(".txt")
    content = txt.read_text(encoding="utf-8")
    head, sep, tail = content.partition(TXT_MARKER)
    head = re.sub(rf"{MODEL_LABEL} \(.*?\n\n(?={re.escape(TXT_MARKER)}|$)", "", head + sep, flags=re.S)
    head = head[: len(head) - len(sep)] if sep else head
    block = (f"{MODEL_LABEL} ({model}, Hochdeutsch, ungeprueft, keine Referenz):\n"
             f"{text}\n\n")
    txt.write_text(head.rstrip("\n") + "\n\n" + block + sep + tail, encoding="utf-8")


class Monitor(threading.Thread):
    """Samples CPU, RAM, memory pressure and thermal state every few seconds."""

    def __init__(self, every: float = 1.0) -> None:
        super().__init__(daemon=True)
        self.every, self.samples, self.stop_reason = every, [], None
        self.proc = psutil.Process()
        self._halt = threading.Event()

    @staticmethod
    def _thermal() -> dict[str, str]:
        out = subprocess.run(["pmset", "-g", "therm"], capture_output=True, text=True).stdout
        vals = dict(re.findall(r"(\w+)\s*=\s*(\d+)", out))
        warn = "No thermal warning level has been recorded" not in out
        return {"cpu_speed_limit": vals.get("CPU_Speed_Limit", "100"), "thermal_warning": str(warn)}

    @staticmethod
    def _pressure() -> int:
        out = subprocess.run(["sysctl", "-n", "kern.memorystatus_vm_pressure_level"],
                             capture_output=True, text=True).stdout.strip()
        return int(out or 1)  # 1 normal, 2 warn, 4 critical

    def run(self) -> None:
        self.proc.cpu_percent(None)
        while not self._halt.wait(self.every):
            th, vm = self._thermal(), psutil.virtual_memory()
            s = {"t": time.time(), "proc_cpu_pct": self.proc.cpu_percent(None),
                 "proc_rss_mb": self.proc.memory_info().rss / 2**20,
                 "sys_cpu_pct": psutil.cpu_percent(None), "sys_mem_used_pct": vm.percent,
                 "mem_pressure": self._pressure(), **th}
            self.samples.append(s)
            if int(th["cpu_speed_limit"]) < 100 or th["thermal_warning"] == "True":
                self.stop_reason = f"thermal: {th}"
            elif s["mem_pressure"] >= 2 or vm.percent >= 90:
                self.stop_reason = f"memory: pressure level {s['mem_pressure']}, {vm.percent}% used"
            if self.stop_reason:
                return

    def halt(self) -> None:
        self._halt.set()

    def summary(self) -> dict:
        if not self.samples:
            return {}
        g = lambda k: [s[k] for s in self.samples]  # noqa: E731
        return {"samples": len(self.samples), "proc_cpu_pct_max": max(g("proc_cpu_pct")),
                "proc_cpu_pct_avg": round(sum(g("proc_cpu_pct")) / len(self.samples), 1),
                "proc_rss_mb_max": round(max(g("proc_rss_mb"))), "sys_mem_used_pct_max": max(g("sys_mem_used_pct")),
                "mem_pressure_max": max(g("mem_pressure")),
                "cpu_speed_limit_min": min(int(x) for x in g("cpu_speed_limit")),
                "thermal_warning_seen": "True" in g("thermal_warning"), "stopped_early": self.stop_reason}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--model-id", default=MODEL, help="name used in labels when --model is a local path")
    ap.add_argument("--write-txt", action="store_true")
    args = ap.parse_args()

    refs = references()
    files = sorted(DATA.glob("[0-9][0-9]_*.mp3"))
    mon = Monitor()
    mon.start()
    t_load = time.perf_counter()
    run(files[0], args.model, "de")  # warm-up: model load and MLX compile not counted
    warmup_s = time.perf_counter() - t_load

    rows = []
    for f in files:
        if mon.stop_reason:
            print(f"STOPPED EARLY: {mon.stop_reason}", file=sys.stderr)
            break
        num, dialect = f.stem[:2], f.stem.split("_")[1]
        # The model is fine-tuned for Swiss German -> Standard German. French files are run
        # with language="fr" (what the bot would need) and with auto-detect.
        langs = ["fr", None] if dialect == "french" else ["de"]
        for lang in langs:
            text, detected, secs = run(f, args.model, lang)
            ref_key = "fr" if (dialect == "french" and detected == "fr") else "de"
            ref = refs.get(num, {}).get(ref_key, "")
            dur = duration(f)
            c = CHECKS[num]
            rows.append({
                "file": f.name, "dialect": dialect, "language_forced": lang, "language_out": detected,
                "audio_s": round(dur, 2), "latency_s": round(secs, 2), "rtf": round(secs / dur, 3),
                "transcript": text,
                "terms": {t: hit(t, text) for t in c["terms"]},
                "amounts": {a: hit(a, text) for a in c["amounts"]},
                "approx_wer_vs_script": round(jiwer.wer(norm(ref), norm(text)), 3) if ref else None,
                "script_ref_lang": ref_key,
            })
            print(f"{f.name} [{lang}] {secs:.2f}s  {text}", flush=True)
        if args.write_txt:
            primary = next(r for r in rows if r["file"] == f.name)
            write_txt(f, primary["transcript"], args.model_id)

    OUT.mkdir(parents=True, exist_ok=True)
    meta = {"model": args.model_id, "runtime": f"mlx-whisper {mlx_whisper.__version__ if hasattr(mlx_whisper, '__version__') else ''}".strip(),
            "machine": f"{platform.machine()} macOS {platform.mac_ver()[0]}, {psutil.virtual_memory().total // 2**30} GB",
            "decoding": "greedy, temperature 0", "warmup_incl_load_s": round(warmup_s, 2)}
    mon.halt()
    meta["resources"] = mon.summary()
    (OUT / "css-9-whisper-swiss-german.json").write_text(
        json.dumps({"meta": meta, "results": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(meta))


if __name__ == "__main__":
    main()
