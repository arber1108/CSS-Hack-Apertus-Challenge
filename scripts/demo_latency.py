"""CSS-100: where the seconds go for the demo questions, measured through the running backend.

Sends the 10 CSS questions (T1-T10, text and dialect from data/guardrail_cases.json) one after the
other to POST /api/answer and prints per question the route, the total time and the seconds per
step (router, 8b extractor, search, 70b answer), read from the Server-Timing header the endpoint
sets (with --stream: from the `steps` of the final event, plus the time to the first text event). At the end: median and max per step. Paste the Markdown into docs/eval.md.

    uv run --group search uvicorn src.api.main:app --port 8000     # in another terminal, needs .env
    uv run python scripts/demo_latency.py                          # one run against localhost:8000
    uv run python scripts/demo_latency.py --runs 2 --out latency.json
    uv run python scripts/demo_latency.py --stream                 # /api/answer/stream, when it exists
    uv run python scripts/demo_latency.py --cases T1,T3,T6

The script waits for /health first and sends one untimed warm-up question, so the first case does
not pay for model loading. Every case calls Apertus on the shared gateway: keep --runs small.
Nothing of the questions or answers is stored, only case id, route, status and timings.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
STEPS = ("router", "8b", "search", "70b")


def official_questions() -> list[dict]:
    data = json.loads((ROOT / "data" / "guardrail_cases.json").read_text(encoding="utf-8"))
    cases = data["cases"] if isinstance(data, dict) else data
    return [{"id": c["id"], "text": c["input"], "lang": c["language"]} for c in cases if c.get("source") == "official"]


def parse_server_timing(value: str | None) -> dict[str, float]:
    """'router;dur=412, 70b;dur=6900' -> {"router": 0.41, "70b": 6.9} (seconds)."""
    steps: dict[str, float] = {}
    for part in (value or "").split(","):
        name, _, params = part.strip().partition(";")
        for param in params.split(";"):
            key, _, number = param.strip().partition("=")
            if name and key == "dur":
                try:
                    steps[name] = round(float(number) / 1000, 2)
                except ValueError:
                    pass
    return steps


def wait_for_health(client: httpx.Client, url: str, timeout: float) -> None:
    deadline = time.monotonic() + timeout
    while True:
        try:
            if client.get(f"{url}/health", timeout=5).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        if time.monotonic() > deadline:
            sys.exit(f"{url}/health did not answer within {timeout:.0f} s: is the backend running?")
        time.sleep(2)


def has_stream_endpoint(client: httpx.Client, url: str) -> bool:
    try:
        return "/api/answer/stream" in client.get(f"{url}/openapi.json", timeout=10).json().get("paths", {})
    except (httpx.HTTPError, ValueError):
        return False


def ask(client: httpx.Client, url: str, question: dict, stream: bool) -> dict:
    """One timed turn. Returns {id, status, route, total, first, steps}; first = time to the first text event (stream; None for fixed replies)."""
    body = {"text": question["text"], "lang": question["lang"], "history": []}
    started = time.perf_counter()
    first = None
    route = None
    if stream:
        with client.stream("POST", f"{url}/api/answer/stream", json=body, timeout=180) as response:
            chunks = []
            for chunk in response.iter_bytes():
                chunks.append(chunk)
                if first is None and b"event: text" in b"".join(chunks[-2:]):  # first words on screen
                    first = round(time.perf_counter() - started, 2)
            status, headers = response.status_code, response.headers
        raw = b"".join(chunks).decode("utf-8", "replace")
        steps = {}
        for event in raw.split("\n\n"):  # server-sent events: "event: final" + "data: {...}"
            lines = event.strip().splitlines()
            data = next((line[5:].strip() for line in lines if line.startswith("data:")), "")
            if "event: final" not in lines or not data:
                continue
            try:
                final = json.loads(data)
            except ValueError:
                continue
            route = (final.get("answer") or {}).get("route")
            steps = {k: v for k, v in (final.get("steps") or {}).items() if isinstance(v, (int, float))}
        total = round(time.perf_counter() - started, 2)
        return {"id": question["id"], "status": status, "route": route, "total": total, "first": first,
                "steps": steps}
    else:
        response = client.post(f"{url}/api/answer", json=body, timeout=180)
        status, headers = response.status_code, response.headers
        if status == 200:
            route = response.json().get("route")
    total = round(time.perf_counter() - started, 2)
    return {"id": question["id"], "status": status, "route": route, "total": total, "first": first,
            "steps": parse_server_timing(headers.get("server-timing"))}


def table(rows: list[dict], stream: bool) -> str:
    head = ["Case", "Route", "Total s", *(["First text s"] if stream else []), *(f"{s} s" for s in STEPS)]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in rows:
        cells = [r["id"], r["route"] or f"HTTP {r['status']}", f"{r['total']:.1f}",
                 *([f"{r['first']:.1f}" if r["first"] is not None else "-"] if stream else []),
                 *(f"{r['steps'][s]:.1f}" if s in r["steps"] else "-" for s in STEPS)]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def summary(rows: list[dict], stream: bool) -> str:
    series = {"total": [r["total"] for r in rows if r["status"] == 200]}
    if stream:
        series["first text"] = [r["first"] for r in rows if r["first"] is not None]
    for s in STEPS:
        series[s] = [r["steps"][s] for r in rows if s in r["steps"]]
    lines = ["| Step | Turns | Median s | Max s |", "|---|---|---|---|"]
    for name, values in series.items():
        if values:
            lines.append(f"| {name} | {len(values)} | {statistics.median(values):.1f} | {max(values):.1f} |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--url", default="http://localhost:8000", help="base URL of the running backend")
    parser.add_argument("--runs", type=int, default=1, help="how often to send all questions (default 1)")
    parser.add_argument("--cases", help="comma-separated case ids, e.g. T1,T3 (default: T1-T10)")
    parser.add_argument("--stream", action="store_true", help="use /api/answer/stream and time the first text event")
    parser.add_argument("--no-warmup", action="store_true", help="skip the untimed warm-up question")
    parser.add_argument("--health-timeout", type=float, default=300, help="seconds to wait for /health")
    parser.add_argument("--out", type=Path, help="write the timings (no text) as JSON")
    args = parser.parse_args(argv)

    url = args.url.rstrip("/")
    questions = official_questions()
    if args.cases:
        wanted = {c.strip().upper() for c in args.cases.split(",")}
        questions = [q for q in questions if q["id"] in wanted]
    with httpx.Client() as client:
        wait_for_health(client, url, args.health_timeout)
        if args.stream and not has_stream_endpoint(client, url):
            sys.exit("--stream: the backend has no /api/answer/stream; run without --stream")
        if not args.no_warmup:
            ask(client, url, questions[0], args.stream)
        runs = []
        for n in range(1, args.runs + 1):
            rows = []
            for q in questions:
                row = ask(client, url, q, args.stream)
                print(f"  run {n} {row['id']} {row['route'] or row['status']} {row['total']:.1f}s {row['steps']}",
                      file=sys.stderr)
                rows.append(row)
            runs.append(rows)
            print(f"\n### Demo latency, run {n} ({'stream' if args.stream else 'POST /api/answer'})\n")
            print(table(rows, args.stream))
            print()
            print(summary(rows, args.stream))
    if args.runs > 1:
        print(f"\n### All {args.runs} runs\n")
        print(summary([r for rows in runs for r in rows], args.stream))
    if args.out:
        args.out.write_text(json.dumps({"url": url, "stream": args.stream, "runs": runs}, indent=2), encoding="utf-8")
    failed = sum(r["status"] != 200 for rows in runs for r in rows)
    if failed:
        print(f"\n{failed} request(s) failed (see the Route column).", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
