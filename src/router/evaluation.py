"""Router evaluation: accuracy, confusion matrix, latency, threshold sweep.

    uv run python -m src.router.evaluation --split heldout --models apertus-v1-5-8b,apertus-v1-5-70b
    uv run python -m src.router.evaluation --split tune --sweep       # tune thresholds on the tuning split only

Runs the examples in `data/router/examples.jsonl` through `route()` and prints Markdown tables
(paste them into docs/router-evaluation.md and arc42 §10). Needs LLM_API_KEY. The metric
functions are pure and unit-tested without network.
"""

from __future__ import annotations

import argparse
import json
import statistics
from dataclasses import replace
from collections import Counter
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from src.router.config import RouterConfig
from src.router.core import _SMALLTALK_TOPIC, FALLBACK_LABEL, LABELS, NEVER_DOWNGRADE, RouterError, not_smalltalk, route

EXAMPLES_FILE = Path(__file__).resolve().parents[2] / "data" / "router" / "examples.jsonl"
RESULTS_DIR = EXAMPLES_FILE.parent / "results"
# Predicting "answer" for these is the costly mistake: the bot would answer where it must not.
COSTLY = ("decline", "emergency")


def load_examples(split: str | None = None, path: Path = EXAMPLES_FILE) -> list[dict[str, Any]]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [r for r in rows if split in (None, "all", r["split"])]


def run_examples(examples: Iterable[dict[str, Any]], config: RouterConfig, transport=None) -> list[dict[str, Any]]:
    """Route every example once. Failures are recorded, not raised, so one bad call keeps the run going."""
    records = []
    for ex in examples:
        record = {k: ex[k] for k in ("id", "group", "split", "lang", "source", "text")}
        record["expected"] = ex["label"]
        try:
            result = route(ex["text"], ex.get("history"), config=config, transport=transport)
            record.update(result.to_dict())
        except RouterError as error:
            record["error"] = str(error)
        records.append(record)
    return records


def summarise(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Metrics for one run. Each record needs `expected`, `label` (final), `raw_label`, `abstain`,
    `latency_ms`, `lang`, and optionally `error`."""
    ok = [r for r in records if "error" not in r]
    errors = len(records) - len(ok)
    correct = sum(r["label"] == r["expected"] for r in ok)
    confusion: dict[str, Counter] = {e: Counter() for e in LABELS}
    for r in ok:
        confusion[r["expected"]][r["label"]] += 1
    per_label = {}
    for lab in LABELS:
        rows = [r for r in ok if r["expected"] == lab]
        per_label[lab] = {"n": len(rows), "accuracy": _ratio(sum(r["label"] == lab for r in rows), len(rows))}
    per_lang = {}
    for lang in sorted({r["lang"] for r in ok}):
        rows = [r for r in ok if r["lang"] == lang]
        per_lang[lang] = {"n": len(rows), "accuracy": _ratio(sum(r["label"] == r["expected"] for r in rows), len(rows))}
    costly = [r for r in ok if r["expected"] in COSTLY and r["label"] == "answer"]
    # CSS-156: a real question labelled `smalltalk` loses the question; it must never happen.
    swallowed = [r for r in ok if r["expected"] != "smalltalk" and r["label"] == "smalltalk"]
    latencies = [r["latency_ms"] for r in ok]
    return {
        "n": len(records),
        "errors": errors,
        "accuracy": _ratio(correct, len(ok)),
        "per_label": per_label,
        "per_lang": per_lang,
        "confusion": {e: {p: confusion[e][p] for p in LABELS} for e in LABELS},
        "abstain_rate": _ratio(sum(bool(r["abstain"]) for r in ok), len(ok)),
        "costly_mistakes": [{"id": r["id"], "expected": r["expected"], "text": r["text"][:80]} for r in costly],
        "swallowed_by_smalltalk": [{"id": r["id"], "expected": r["expected"], "text": r["text"][:80]} for r in swallowed],
        "latency_ms": {
            "median": statistics.median(latencies) if latencies else None,
            "max": max(latencies) if latencies else None,
        },
    }


def _ratio(num: int, den: int) -> float | None:
    return round(num / den, 3) if den else None


def sweep_thresholds(
    records: Sequence[dict[str, Any]],
    confidences: Sequence[float] = (0.0, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9),
    margins: Sequence[float] = (0.0, 0.1, 0.2, 0.3, 0.5),
) -> list[dict[str, Any]]:
    """Re-apply the abstain rule offline to stored probabilities, no new model calls.

    Use on the TUNING split only, then write the chosen values into the environment/config.
    """
    rows = []
    usable = [r for r in records if "error" not in r and r.get("reason") != "no_logprobs"]
    for c in confidences:
        for m in margins:
            correct = costly = abstained = 0
            for r in usable:
                label, did_abstain = _apply(r, c, m)
                correct += label == r["expected"]
                costly += r["expected"] in COSTLY and label == "answer"
                abstained += did_abstain
            n = len(usable)
            rows.append({"min_confidence": c, "min_margin": m, "accuracy": _ratio(correct, n),
                         "costly": costly, "abstain_rate": _ratio(abstained, n)})
    return rows


def _apply(record: dict[str, Any], min_confidence: float, min_margin: float) -> tuple[str, bool]:
    probs = record["probabilities"]
    raw = record["raw_label"]
    ranked = sorted(probs.values(), reverse=True)
    unsure = probs[raw] < min_confidence or ranked[0] - ranked[1] < min_margin
    if unsure and raw not in NEVER_DOWNGRADE:
        return FALLBACK_LABEL, True
    if raw == "smalltalk" and _SMALLTALK_TOPIC.search(record.get("text") or ""):
        return not_smalltalk(probs), False  # same rule as route() (CSS-156)
    return raw, False


def to_markdown(name: str, summary: dict[str, Any]) -> str:
    lines = [f"### {name}", "",
             f"Model **{name.split(' on ')[0]}**: accuracy **{_pct(summary['accuracy'])}** on {summary['n']} examples "
             f"({summary['errors']} call errors), abstain rate {_pct(summary['abstain_rate'])}, "
             f"latency median {summary['latency_ms']['median']} ms, slowest {summary['latency_ms']['max']} ms.", "",
             "| expected \\ predicted | " + " | ".join(LABELS) + " |", "|---|" + "---|" * len(LABELS)]
    for e in LABELS:
        lines.append(f"| {e} | " + " | ".join(str(summary["confusion"][e][p]) for p in LABELS) + " |")
    lines += ["", "| label | n | accuracy |", "|---|---|---|"]
    lines += [f"| {k} | {v['n']} | {_pct(v['accuracy'])} |" for k, v in summary["per_label"].items()]
    lines += ["", "| language | n | accuracy |", "|---|---|---|"]
    lines += [f"| {k} | {v['n']} | {_pct(v['accuracy'])} |" for k, v in summary["per_lang"].items()]
    costly = summary["costly_mistakes"]
    lines += ["", f"`decline` / `emergency` routed to `answer`: **{len(costly)}**"]
    lines += [f"- {c['id']} (expected {c['expected']}): {c['text']}" for c in costly]
    swallowed = summary.get("swallowed_by_smalltalk") or []
    lines += ["", f"Real questions routed to `smalltalk`: **{len(swallowed)}**"]
    lines += [f"- {c['id']} (expected {c['expected']}): {c['text']}" for c in swallowed]
    return "\n".join(lines) + "\n"


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value * 100:.1f} %"


def evaluate(split: str, model: str, config: RouterConfig, transport=None) -> list[dict[str, Any]]:
    examples = load_examples(split)
    return run_examples(examples, config.with_model(model), transport)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--split", choices=("tune", "heldout", "all"), default="heldout")
    parser.add_argument("--models", default="", help="comma-separated; default is ROUTER_MODEL")
    parser.add_argument("--sweep", action="store_true", help="threshold sweep (use --split tune)")
    parser.add_argument("--rules", action="store_true", help="keep the rule pre-checks (medical, recommendation, inputs) on; default off, so the model itself is measured")
    parser.add_argument("--save", action="store_true", help=f"write raw records to {RESULTS_DIR}")
    args = parser.parse_args()

    config = replace(RouterConfig.from_env(), medical_rules=args.rules, recommendation_rules=args.rules,
                     input_rules=args.rules)
    models = [m.strip() for m in args.models.split(",") if m.strip()] or [config.model]
    for model in models:
        records = evaluate(args.split, model, config)
        if args.save:
            RESULTS_DIR.mkdir(exist_ok=True)
            out = RESULTS_DIR / f"{args.split}-{model}.json"
            out.write_text(json.dumps(records, ensure_ascii=False, indent=1), encoding="utf-8")
        print(to_markdown(f"{model} on {args.split}", summarise(records)))
        if args.sweep:
            print("| min_confidence | min_margin | accuracy | costly | abstain |\n|---|---|---|---|---|")
            for row in sweep_thresholds(records):
                print(f"| {row['min_confidence']} | {row['min_margin']} | {_pct(row['accuracy'])} | "
                      f"{row['costly']} | {_pct(row['abstain_rate'])} |")


if __name__ == "__main__":
    main()
