"""CSS-39: small load test of the voicebot API, to see how it scales beyond the demo.

Sends requests from 1, 5 and 10 simultaneous users (closed loop: each user waits for its answer
and then sends the next request) and measures latency, throughput and errors per level.

    uv run uvicorn src.api.main:app --port 8010            # the server under test, in another terminal
    uv run python scripts/load_test.py --url http://localhost:8010 --target stt
    uv run python scripts/load_test.py --url http://localhost:8010 --target answer --rounds 1
    uv run python scripts/load_test.py --url http://localhost:8000 --target stt --label docker-cpu

Targets:
    stt     POST /api/stt with the 10 CSS test audios (data/NN_*.mp3), runs only on this machine
    answer  POST /api/answer with the 10 CSS questions as text; every turn calls Apertus on the
            shared Keera gateway (about 150 hackathon users), so keep --rounds small

Options: --users 1,5,10 (levels), --rounds N (requests per user and level), --server-pid PID
(also sample CPU and memory of the server process, e.g. the uvicorn PID; not for Docker),
--docker (the server runs in Docker, see Safety),
--label (name of the setup, e.g. mlx-m4 or docker-cpu), --out (JSON report).

Safety: the same guard as the STT model tests (tests/resource_guard.py) stops the run on a
thermal warning, memory pressure "warn" or 90 % RAM. With --docker only memory pressure "critical"
counts, because the Docker VM has a fixed amount of RAM and cannot push the Mac further.
The report is written also when it stops early.
Nothing of the requests or answers is stored, only status codes and timings.
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.testset import load_css_cases  # noqa: E402
from tests.resource_guard import ResourceGuard  # noqa: E402

AUDIO = sorted((ROOT / "data").glob("[0-9][0-9]_*.mp3"))
TIMEOUT_S = 300.0


def stt_payloads() -> list[tuple[str, bytes]]:
    return [(p.name, p.read_bytes()) for p in AUDIO]


def answer_payloads() -> list[dict]:
    # German text of every CSS case (the two French cases also exist in German; take the French one).
    cases = [c for c in load_css_cases() if not c["id"].endswith("-de")]
    return [{"text": c["input"], "lang": c["language"]} for c in cases]


def send(client: httpx.Client, target: str, payload) -> dict:
    start = time.perf_counter()
    try:
        if target == "stt":
            name, data = payload
            r = client.post("/api/stt", files={"audio": (name, data, "audio/mpeg")})
        else:
            r = client.post("/api/answer", json=payload)
        status = r.status_code
        server_ms = r.json().get("latency_ms") if target == "stt" and status == 200 else None
    except httpx.HTTPError as e:
        status, server_ms = type(e).__name__, None
    return {"status": status, "latency_s": time.perf_counter() - start, "server_ms": server_ms}


class ProcessSampler(threading.Thread):
    """CPU and memory of the server process, once a second."""

    def __init__(self, pid: int) -> None:
        super().__init__(daemon=True)
        self.proc = psutil.Process(pid)
        self.samples: list[tuple[float, float]] = []
        self._halt = threading.Event()

    def run(self) -> None:
        procs = [self.proc, *self.proc.children(recursive=True)]
        for p in procs:
            p.cpu_percent(None)
        while not self._halt.wait(1.0):
            cpu = rss = 0.0
            for p in procs:
                try:
                    cpu += p.cpu_percent(None)
                    rss += p.memory_info().rss / 2**20
                except psutil.Error:
                    pass
            self.samples.append((cpu, rss))

    def halt(self) -> dict | None:
        self._halt.set()
        if not self.samples:
            return None
        cpu = [s[0] for s in self.samples]
        return {"cpu_pct_avg": round(statistics.mean(cpu)), "cpu_pct_max": round(max(cpu)),
                "rss_mb_max": round(max(s[1] for s in self.samples))}


def pct(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(q * (len(ordered) - 1)))]


def run_level(url: str, target: str, payloads: list, users: int, rounds: int, guard: ResourceGuard,
              server_pid: int | None) -> dict:
    results: list[dict] = []
    lock = threading.Lock()

    def user(index: int) -> None:
        with httpx.Client(base_url=url, timeout=TIMEOUT_S) as client:
            for r in range(rounds):
                if guard.stop_reason:
                    return
                outcome = send(client, target, payloads[(index * rounds + r) % len(payloads)])
                with lock:
                    results.append(outcome)

    sampler = ProcessSampler(server_pid) if server_pid else None
    if sampler:
        sampler.start()
    start = time.perf_counter()
    threads = [threading.Thread(target=user, args=(i,)) for i in range(users)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    wall = time.perf_counter() - start

    ok = [r["latency_s"] for r in results if r["status"] == 200]
    server = [r["server_ms"] / 1000 for r in results if r["server_ms"] is not None]
    errors: dict[str, int] = {}
    for r in results:
        if r["status"] != 200:
            errors[str(r["status"])] = errors.get(str(r["status"]), 0) + 1
    level = {
        "users": users, "requests": len(results), "ok": len(ok), "errors": errors,
        "wall_s": round(wall, 1), "throughput_per_min": round(len(ok) / wall * 60, 1) if wall else 0,
    }
    if ok:
        level |= {"p50_s": round(statistics.median(ok), 1), "p95_s": round(pct(ok, 0.95), 1),
                  "max_s": round(max(ok), 1)}
    if server:  # STT only: latency_ms the server reports (includes waiting for the model lock)
        level["server_s_avg"] = round(statistics.mean(server), 1)
    if sampler:
        level["server"] = sampler.halt()
    return level


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--target", choices=("stt", "answer"), required=True)
    parser.add_argument("--users", default="1,5,10")
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--server-pid", type=int)
    parser.add_argument("--label", default="")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--docker", action="store_true",
                        help="server runs in Docker: ignore macOS memory pressure 'warn' (the VM has fixed RAM); "
                             "thermal warning and 90 %% RAM still stop the run")
    args = parser.parse_args()

    health = httpx.get(f"{args.url}/health", timeout=10).json()
    if health.get("status") != "ok":
        print(f"server not ready: {health}")
        return 2
    payloads = stt_payloads() if args.target == "stt" else answer_payloads()
    levels = [int(u) for u in args.users.split(",")]

    guard = ResourceGuard(stop_pressure=4 if args.docker else 2)
    guard.start()
    report = {
        "issue": "CSS-39", "target": args.target, "label": args.label, "url": args.url,
        "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "commit": subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                                 text=True, cwd=ROOT).stdout.strip(),
        "client": f"{platform.system()} {platform.machine()}, {psutil.cpu_count()} cores, "
                  f"{psutil.virtual_memory().total / 2**30:.0f} GB RAM",
        "server_health": health, "rounds_per_user": args.rounds, "levels": [],
    }
    try:
        for users in levels:
            print(f"{args.target}: {users} users x {args.rounds} requests ...", flush=True)
            level = run_level(args.url, args.target, payloads, users, args.rounds, guard, args.server_pid)
            report["levels"].append(level)
            print("  " + json.dumps(level), flush=True)
            if guard.stop_reason:
                break
    finally:
        guard.halt()
        report["resources"] = guard.summary()
        report["stopped"] = guard.stop_reason

    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    out = args.out or ROOT / "docs" / "scalability" / f"{stamp}-{args.target}-{args.label or 'run'}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")

    print(f"\n| Users | Requests | OK | p50 s | p95 s | max s | per min | errors |")
    print("|---|---|---|---|---|---|---|---|")
    for lv in report["levels"]:
        print(f"| {lv['users']} | {lv['requests']} | {lv['ok']} | {lv.get('p50_s', '-')} | {lv.get('p95_s', '-')} "
              f"| {lv.get('max_s', '-')} | {lv['throughput_per_min']} | {lv['errors'] or '-'} |")
    print(f"\nresources: {report['resources']}\nreport: {out.relative_to(ROOT)}")
    return 3 if guard.stop_reason else 0


if __name__ == "__main__":
    sys.exit(main())
