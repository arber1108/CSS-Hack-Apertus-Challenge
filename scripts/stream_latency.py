"""Time to first word with streaming (CSS-97, arc42 AD19), against a running backend.

Sends T1-T10 and the first N text-set questions one after the other to `POST /api/answer/stream`,
measures the time to the first `text` event and to `final`, and (unless --no-compare) sends the same
question to the plain `POST /api/answer` to check that streaming does not change the answer
(same route and answer text; temperature 0, so only a retry may differ).

    uv run --group search uvicorn src.api.main:app --port 8000     # needs .env (gateway)
    uv run python scripts/stream_latency.py --url http://localhost:8000 [--synthetic 10] [--out run.json]

Prints a Markdown table per case and a summary (median / max) ready for docs/eval.md. Only the public
test questions and timings are printed or written, never anything else (AD10).
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.answer_eval import _history, official_cases, synthetic_cases  # noqa: E402


def read_events(lines) -> list[tuple[str, dict, float]]:
    """(event, data, seconds since start) for each server-sent event; `start` is set by the caller."""
    events, name = [], None
    for line in lines:
        if line.startswith("event:"):
            name = line[6:].strip()
        elif line.startswith("data:") and name:
            events.append((name, json.loads(line[5:].strip()), time.perf_counter()))
            name = None
    return events


def streamed(client: httpx.Client, url: str, body: dict) -> dict[str, Any]:
    started = time.perf_counter()
    with client.stream("POST", f"{url}/api/answer/stream", json=body) as response:
        response.raise_for_status()
        events = read_events(response.iter_lines())
    texts = [d["text"] for e, d, _ in events if e == "text"]
    final = next((d["answer"] for e, d, _ in events if e == "final"), None)
    first = next((t - started for e, _, t in events if e == "text"), None)
    end = events[-1][2] - started if events else None
    final_text = (final or {}).get("answer_text") or ""
    return {
        "first_s": round(first, 2) if first is not None else None,
        "total_s": round(end, 2) if end is not None else None,
        "text_events": len(texts),
        "reset": any(e == "reset" for e, _, _ in events),
        "error": next((d.get("code") for e, d, _ in events if e == "error"), None),
        # the streamed text was cut or replaced: the final answer does not continue what was shown
        "replaced": bool(texts) and not final_text.startswith(texts[-1]),
        "route": (final or {}).get("route"),
        "answer_text": final_text,
    }


def plain(client: httpx.Client, url: str, body: dict) -> dict[str, Any]:
    started = time.perf_counter()
    response = client.post(f"{url}/api/answer", json=body)
    response.raise_for_status()
    answer = response.json()
    return {"total_s": round(time.perf_counter() - started, 2), "route": answer.get("route"),
            "answer_text": answer.get("answer_text") or ""}


def summary(values: list[float]) -> str:
    return f"{statistics.median(values):.1f} / {max(values):.1f} s" if values else "-"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--synthetic", type=int, default=10, help="number of text-set questions after T1-T10")
    parser.add_argument("--no-compare", action="store_true", help="skip the plain /api/answer call per case")
    parser.add_argument("--out", type=Path, help="write the per-case results as JSON")
    args = parser.parse_args(argv)
    url = args.url.rstrip("/")
    cases = official_cases() + synthetic_cases()[: args.synthetic]
    rows = []
    with httpx.Client(timeout=180) as client:
        for case in cases:
            body = {"text": case["input"], "lang": case.get("language"), "history": _history(case)}
            try:
                s = streamed(client, url, body)
            except httpx.HTTPError as error:
                print(f"{case['id']}: stream failed: {type(error).__name__}", file=sys.stderr)
                continue
            row = {"id": case["id"], **s}
            if not args.no_compare:
                try:
                    p = plain(client, url, body)
                    row["plain_s"] = p["total_s"]
                    row["same"] = p["route"] == s["route"] and p["answer_text"] == s["answer_text"]
                except httpx.HTTPError as error:
                    print(f"{case['id']}: plain failed: {type(error).__name__}", file=sys.stderr)
            rows.append(row)
            print(f"  {row['id']}: first {row['first_s']} s, final {row['total_s']} s, route {row['route']}"
                  f"{', reset' if row['reset'] else ''}{', replaced' if row['replaced'] else ''}"
                  f"{'' if row.get('same', True) else ', DIFFERS from /api/answer'}", file=sys.stderr)

    print("| Case | Route | First word | Final | Plain /api/answer | Same answer | Reset | Streamed text replaced |")
    print("|---|---|---|---|---|---|---|---|")
    for r in rows:
        print(f"| {r['id']} | {r['route']} | {r['first_s'] if r['first_s'] is not None else '-'} | {r['total_s']} | "
              f"{r.get('plain_s', '-')} | {'yes' if r.get('same', True) else 'no'} | {'yes' if r['reset'] else ''} | "
              f"{'yes' if r['replaced'] else ''} |")
    firsts = [r["first_s"] for r in rows if r["first_s"] is not None]
    finals = [r["total_s"] for r in rows if r["total_s"] is not None]
    plains = [r["plain_s"] for r in rows if r.get("plain_s") is not None]
    print()
    print(f"- cases: {len(rows)}; streamed: {len(firsts)}; nothing streamed (fixed replies, or the first sentence "
          f"failed a check): {len(rows) - len(firsts)}")
    print(f"- first word (median / max): {summary(firsts)}")
    print(f"- final answer, streamed (median / max): {summary(finals)}")
    if plains:
        print(f"- plain /api/answer (median / max): {summary(plains)}")
        print(f"- same route and answer text as /api/answer: {sum(r.get('same', False) for r in rows)}/{len(rows)}")
    print(f"- reset (second 70B call): {sum(r['reset'] for r in rows)}; streamed text replaced by the final answer: "
          f"{sum(r['replaced'] for r in rows)}; errors: {sum(bool(r['error']) for r in rows)}")
    if args.out:
        args.out.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
