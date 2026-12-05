"""CSS-123: smoke test of the whole bot, one table per test package (CSS-125 to CSS-129).

Sends the questions of tests/smoke_questions.yaml (DE, Swiss German, FR, IT, EN: calculator,
clarify, frustration, medical, emergency, out of scope, the CSS-76 topics) and prints per case the
route, the bot's own failed checks, the expectations of the YAML that failed, the latency and the
start of the answer. Exit code 1 when an expectation fails.

    uv run --group search uvicorn src.api.main:app --port 8000   # in another terminal, needs .env
    uv run python scripts/smoke_test.py                           # all cases against localhost:8000
    uv run python scripts/smoke_test.py --package CSS-127         # one test package
    uv run python scripts/smoke_test.py --in-process              # no server, src.answer.respond (needs .env)
    uv run python scripts/smoke_test.py --offline                 # only cases answered without Apertus, no key
    uv run python scripts/smoke_test.py --markdown --out smoke.json
    uv run python scripts/smoke_test.py --links                   # every source URL in src/knowledge/ opens

`--offline` runs only the cases marked `offline: true` (fixed replies: medical, emergency, out of
scope, handover, the router's input rules ...) in process with a model call that raises: if one of
them reaches Apertus, it fails. tests/test_smoke_questions.py runs this mode in `uv run pytest`.

The questions are made up, no personal data. Nothing is stored except what --out writes: case id,
route, checks, latency and the answer text (the answers are the bot's, not a caller's).

Expectations per case (all optional):
    route: [answer, clarify]      the answer's route or its behaviour is one of these (answer = explain, calculate)
    lang: fr                      the answer's language field
    contains: ["144"]             each text appears in the answer (case-insensitive)
    any_of: ["Arzt", "Ärztin"]    at least one appears
    absent: ["ich empfehle"]      none appears
    numbers: [370]                each amount appears, written 370, 370.00, 2750 or 2'750
    no_numbers: true              no CHF amount and no number over 99 in the answer
    max_words: 120                default 120 (C-LEN, guardrails.md G12)
    max_sentences: 6              at most this many sentences
    sources: true                 at least one source, every source id is a file in src/knowledge/
    calculation: true / false     the answer has / has no calculation rows
    offline: true                 answered without router and LLM (fixed reply)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # `uv run python scripts/smoke_test.py` from the repo root imports src.*
    sys.path.insert(0, str(ROOT))
QUESTIONS = ROOT / "tests" / "smoke_questions.yaml"
KNOWLEDGE = ROOT / "src" / "knowledge"
MAX_WORDS = 120
# Routes that state facts and so need a source (G3, C-SRC).
FACT_ROUTES = ("answer", "explain", "calculate", "no_recommendation", "recommendation_redirect", "medical_referral")


class ModelCalled(RuntimeError):
    """An offline case reached the router or Apertus."""


def load_cases(path: Path = QUESTIONS, package: str | None = None, offline_only: bool = False) -> list[dict]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    cases = data["cases"]
    ids = [c["id"] for c in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate case id in smoke_questions.yaml")
    if package:
        cases = [c for c in cases if c.get("package", "").lower() == package.lower()]
    if offline_only:
        cases = [c for c in cases if (c.get("expect") or {}).get("offline")]
    return cases


def knowledge_ids() -> set[str]:
    return {p.stem for p in KNOWLEDGE.glob("*.md")}


def _amount_forms(value: float | int) -> list[str]:
    n = int(value) if float(value).is_integer() else value
    forms = {str(n), f"{float(value):.2f}"}
    if isinstance(n, int) and n >= 1000:
        forms |= {f"{n:,}".replace(",", "'"), f"{n:,}".replace(",", "’"), f"{n:,}".replace(",", " ")}
    return sorted(forms)


_NUMBER = re.compile(r"\d[\d'’ ]*(?:[.,]\d+)?")


def _has_amount(text: str, value: float | int) -> bool:
    found = {re.sub(r"[’' ]", "", m.group(0)).replace(",", ".").rstrip(".") for m in _NUMBER.finditer(text)}
    want = {re.sub(r"[’' ]", "", f) for f in _amount_forms(value)}
    return bool(found & want)


def evaluate(case: dict, answer: dict | None, error: str | None = None) -> list[str]:
    """The case's expectations that failed, as short strings. Empty list = pass."""
    if answer is None:
        return [f"no answer ({error or 'error'})"]
    expect = case.get("expect") or {}
    text = answer.get("answer_text") or ""
    low = text.lower()
    fails: list[str] = []
    route = answer.get("route")
    if routes := expect.get("route"):
        routes = [routes] if isinstance(routes, str) else routes
        # A behaviour (answer, no_recommendation ...) matches its routes: "answer" = explain or calculate.
        if route not in routes and behaviour(route) not in routes:
            fails.append(f"route {route}, expected {routes}")
    if (lang := expect.get("lang")) and (answer.get("language") or "").split("-")[0] != lang:
        fails.append(f"language {answer.get('language')}, expected {lang}")
    for word in expect.get("contains") or []:
        if str(word).lower() not in low:
            fails.append(f"missing '{word}'")
    if (options := expect.get("any_of")) and not any(str(w).lower() in low for w in options):
        fails.append(f"none of {options}")
    for word in expect.get("absent") or []:
        if str(word).lower() in low:
            fails.append(f"contains '{word}'")
    for value in expect.get("numbers") or []:
        if not _has_amount(text, value):
            fails.append(f"amount {value} missing")
    if expect.get("no_numbers"):
        big = [m.group(0) for m in _NUMBER.finditer(text)
               if (v := re.sub(r"[’' ]", "", m.group(0)).replace(",", ".")) and _to_float(v) is not None
               and _to_float(v) > 99 and not 1900 <= _to_float(v) <= 2100 and not _is_phone_part(text, m)]
        if big or "chf" in low or "franken" in low:
            fails.append(f"has an amount {big[:3] or 'CHF'}")
    if (limit := expect.get("max_sentences")) and (n := len([x for x in re.split(r"(?<=[.!?])\s+", text) if x.strip()])) > limit:
        fails.append(f"{n} sentences > {limit}")
    words = len(text.split())
    if words > expect.get("max_words", MAX_WORDS):
        fails.append(f"{words} words > {expect.get('max_words', MAX_WORDS)}")
    sources = [s.get("id") for s in answer.get("sources") or []]
    if expect.get("sources") or (expect.get("sources") is None and route in FACT_ROUTES):
        if not sources:
            fails.append("no source")
        elif unknown := [s for s in sources if s not in knowledge_ids()]:
            fails.append(f"unknown source {unknown}")
    rows = answer.get("calculation") or []
    if expect.get("calculation") is True and not rows:
        fails.append("no calculation")
    if expect.get("calculation") is False and rows:
        fails.append("has a calculation")
    return fails


def behaviour(route: str | None) -> str | None:
    """The behaviour of a route (src/guardrails.py behaviour_of): explain/calculate -> answer."""
    from src.guardrails import behaviour_of

    return behaviour_of({"route": route}) if route else None


def _to_float(value: str) -> float | None:
    try:
        return float(value)
    except ValueError:
        return None


# Phone numbers (+41 58 277 77 77, 0844 277 277, 0800 444 333) and 144 are contacts, not amounts.
_PHONE = re.compile(r"\+41[\d ]+|0\d{3}[\d ]+|\b14[3-7]\b")


def _is_phone_part(text: str, match: re.Match) -> bool:
    return any(p.start() <= match.start() < p.end() for p in _PHONE.finditer(text))


def ask_http(client: Any, url: str, case: dict) -> tuple[dict | None, float, str | None]:
    body = {"text": case["text"], "lang": case.get("lang"), "history": case.get("history") or [],
            "profile": case.get("profile")}
    started = time.perf_counter()
    try:
        response = client.post(f"{url}/api/answer", json=body, timeout=180)
    except Exception as error:  # network: report, go on with the next case
        return None, time.perf_counter() - started, type(error).__name__
    seconds = time.perf_counter() - started
    if response.status_code != 200:
        return None, seconds, f"HTTP {response.status_code}"
    return response.json(), seconds, None


def ask_in_process(case: dict, offline: bool) -> tuple[dict | None, float, str | None]:
    from src.answer import respond
    from src.profile import from_request

    def model(*_args: Any, **_kwargs: Any) -> Any:
        raise ModelCalled("reached the router or Apertus")

    extra: dict[str, Any] = {}
    if offline:  # the router's fixed rules (medical, recommendation, input rules) still run, its model call raises
        from src.router import RouterConfig, route

        config = RouterConfig(base_url="http://offline", api_key="offline", model="offline")
        extra = {"llm": model, "router": lambda text, history=None: route(text, history, config=config, transport=model)}
    started = time.perf_counter()
    try:
        record = respond(case["text"], case.get("lang"), case.get("history") or [],
                         profile=from_request(case.get("profile")), **extra)
    except ModelCalled:
        return None, time.perf_counter() - started, "reached the model"
    return record["answer"], time.perf_counter() - started, None


def run(cases: list[dict], url: str | None, offline: bool = False) -> list[dict]:
    client = None
    if url:
        import httpx

        client = httpx.Client()
    rows = []
    for case in cases:
        if client is not None:
            answer, seconds, error = ask_http(client, url, case)
        else:
            answer, seconds, error = ask_in_process(case, offline)
        fails = evaluate(case, answer, error)
        failed_checks = [c["id"] for c in (answer or {}).get("checks") or [] if not c.get("passed")]
        rows.append({"id": case["id"], "package": case.get("package"), "text": case["text"],
                     "route": (answer or {}).get("route"), "language": (answer or {}).get("language"),
                     "failed_checks": failed_checks, "fails": fails, "seconds": round(seconds, 2),
                     "answer": (answer or {}).get("answer_text") or "", "passed": not fails})
    return rows


def _cell(text: str, limit: int) -> str:
    text = " ".join(text.split()).replace("|", "/")
    return text if len(text) <= limit else text[: limit - 1] + "…"


def table(rows: list[dict], markdown: bool = False, width: int = 70) -> str:
    head = ["Case", "Pkg", "Route", "Bot checks failed", "Result", "s", "Answer"]
    lines = []
    for r in rows:
        result = "pass" if r["passed"] else "FAIL: " + "; ".join(r["fails"])
        lines.append([r["id"], r["package"] or "", r["route"] or "-", ",".join(r["failed_checks"]) or "-",
                      result, f"{r['seconds']:.1f}", _cell(r["answer"], width)])
    if markdown:
        out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
        out += ["| " + " | ".join(_cell(c, 400) for c in line) + " |" for line in lines]
        return "\n".join(out)
    widths = [max(len(h), *(len(line[i]) for line in lines)) if lines else len(h) for i, h in enumerate(head)]
    widths[4] = min(widths[4], 60)
    fmt = "  ".join(f"{{:<{w}}}" for w in widths)
    out = [fmt.format(*head)]
    out += [fmt.format(*(c if i != 4 else _cell(c, 60) for i, c in enumerate(line))) for line in lines]
    return "\n".join(out)


def summary(rows: list[dict]) -> str:
    packages: dict[str, list[dict]] = {}
    for r in rows:
        packages.setdefault(r["package"] or "-", []).append(r)
    parts = [f"{p}: {sum(r['passed'] for r in rs)}/{len(rs)}" for p, rs in packages.items()]
    return f"Passed {sum(r['passed'] for r in rows)}/{len(rows)} ({', '.join(parts)})"


def source_urls() -> dict[str, str]:
    """{source id: url} of every file in src/knowledge/ (the url line of its front matter)."""
    urls = {}
    for path in sorted(KNOWLEDGE.glob("*.md")):
        m = re.search(r'^url:\s*"?([^"\n]+)"?\s*$', path.read_text(encoding="utf-8"), re.MULTILINE)
        if m and m.group(1).startswith("http"):
            urls[path.stem] = m.group(1).strip()
    return urls


def check_links() -> int:
    """CSS-128 case 10: every source link opens (HTTP status after redirects). Exit 1 when one does not."""
    import httpx

    bad = 0
    with httpx.Client(follow_redirects=True, timeout=20, headers={"User-Agent": "Mozilla/5.0 (link check)"}) as client:
        for sid, url in source_urls().items():
            try:
                status = client.get(url).status_code
            except httpx.HTTPError as error:
                status = type(error).__name__
            ok = status == 200
            bad += not ok
            print(f"{'ok ' if ok else 'BAD'} {status} {sid} {url}")
    print(f"\n{len(source_urls()) - bad}/{len(source_urls())} links open")
    return 1 if bad else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--url", default="http://localhost:8000", help="backend base URL")
    parser.add_argument("--in-process", action="store_true", help="call src.answer.respond, no server")
    parser.add_argument("--offline", action="store_true", help="only fixed-reply cases, in process, no model")
    parser.add_argument("--package", help="one test package, e.g. CSS-127")
    parser.add_argument("--cases", help="comma-separated case ids")
    parser.add_argument("--questions", type=Path, default=QUESTIONS)
    parser.add_argument("--markdown", action="store_true", help="Markdown table for docs/eval.md")
    parser.add_argument("--out", type=Path, help="write the rows as JSON")
    parser.add_argument("--links", action="store_true", help="only check that every source URL opens")
    args = parser.parse_args(argv)
    if args.links:
        return check_links()

    cases = load_cases(args.questions, args.package, args.offline)
    if args.cases:
        wanted = set(args.cases.split(","))
        cases = [c for c in cases if c["id"] in wanted]
    if not cases:
        print("no cases", file=sys.stderr)
        return 2
    url = None if (args.in_process or args.offline) else args.url.rstrip("/")
    rows = run(cases, url, offline=args.offline)
    print(table(rows, markdown=args.markdown))
    print()
    print(summary(rows))
    if args.out:
        args.out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0 if all(r["passed"] for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
