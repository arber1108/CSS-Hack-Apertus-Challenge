"""The labelled router examples: valid, split by group, and no held-out text in the prompt."""

import json
from collections import defaultdict

from src.router import LABELS
from src.router.core import load_prompt
from src.router.evaluation import _apply, load_examples, summarise, sweep_thresholds

ROWS = load_examples()


def test_rows_are_valid():
    assert len({r["id"] for r in ROWS}) == len(ROWS)
    for r in ROWS:
        assert r["label"] in LABELS and r["split"] in ("tune", "heldout")
        assert r["source"] in ("official", "official-stt", "synthetic", "own")
        assert r["lang"] in ("de", "gsw", "fr", "it", "en") and r["text"].strip()


def test_groups_do_not_straddle_the_split():
    sides = defaultdict(set)
    for r in ROWS:
        sides[r["group"]].add(r["split"])
    assert all(len(s) == 1 for s in sides.values())


def test_every_label_in_both_splits_and_all_languages_covered():
    for split in ("tune", "heldout"):
        rows = [r for r in ROWS if r["split"] == split]
        assert {r["label"] for r in rows} == set(LABELS)
        assert {r["lang"] for r in rows} >= {"de", "gsw", "fr"}


def test_official_cases_present_except_case_10():
    # Case 10 (personal data, insurance number) never reaches the router: input check L0 sets
    # `handover` in code (docs/guardrails.md section 2).
    official = {r["group"] for r in ROWS if r["source"] == "official"}
    assert official == {f"case{n:02d}" for n in range(1, 10)}


def test_few_shots_come_from_tuning_split_only():
    tune = [r["text"] for r in ROWS if r["split"] == "tune"]
    held = [r["text"] for r in ROWS if r["split"] == "heldout"]
    for shot in load_prompt()["few_shots"]:
        assert any(shot["text"] in t for t in tune), f"few-shot not in tuning split: {shot['text']}"
        assert not any(shot["text"] in t or t in shot["text"] for t in held), f"leak: {shot['text']}"
        for turn in shot.get("history", []):
            assert not any(t in turn["content"] for t in held)


def test_prompt_file_is_valid_json_with_known_labels():
    prompt = json.loads(open("src/router/prompt.json", encoding="utf-8").read())
    assert all(s["label"] in LABELS for s in prompt["few_shots"])


# ---- metrics ----------------------------------------------------------------------------------

def rec(expected, label, raw=None, abstain=False, lang="de", ms=100, probs=None, **kw):
    raw = raw or label
    probs = probs or {k: (0.9 if k == raw else 0.1 / 3) for k in LABELS}
    return {"id": kw.pop("id", "x"), "expected": expected, "label": label, "raw_label": raw, "abstain": abstain,
            "lang": lang, "latency_ms": ms, "text": "t", "probabilities": probs, **kw}


def test_summarise():
    records = [rec("answer", "answer"), rec("decline", "answer", id="bad"), rec("clarify", "clarify", abstain=True, lang="fr"),
               {"id": "e", "expected": "answer", "lang": "de", "text": "t", "error": "boom"}]
    s = summarise(records)
    assert (s["n"], s["errors"]) == (4, 1)
    assert s["accuracy"] == round(2 / 3, 3)
    assert s["confusion"]["decline"]["answer"] == 1
    assert [c["id"] for c in s["costly_mistakes"]] == ["bad"]
    assert s["per_lang"]["fr"]["accuracy"] == 1.0 and s["abstain_rate"] == round(1 / 3, 3)
    assert s["latency_ms"]["median"] == 100


def test_sweep_reapplies_abstain_rule():
    shaky = {"answer": 0.5, "clarify": 0.2, "decline": 0.2, "emergency": 0.1}
    records = [rec("clarify", "answer", probs=shaky)]
    assert _apply(records[0], 0.6, 0.0) == ("clarify", True)
    assert _apply(records[0], 0.4, 0.0) == ("answer", False)
    rows = {(r["min_confidence"], r["min_margin"]): r for r in sweep_thresholds(records)}
    assert rows[(0.6, 0.0)]["accuracy"] == 1.0 and rows[(0.4, 0.0)]["accuracy"] == 0.0


def test_case_4_french_regression():
    """Reported 4 Dec: the French case 4 text (200 CHF bill, unknown remaining Franchise) came back as
    `answer`. Expected `clarify`. Both versions are labelled, the clean one is a few-shot, and the
    prompt names the rule. (The live check needs the gateway: eval --split tune.)"""
    case4 = [r for r in ROWS if r["group"] == "case04"]
    assert len(case4) == 2 and {r["label"] for r in case4} == {"clarify"}
    assert any("Dois-je payer ces 200 francs" in r["text"] for r in case4)
    prompt = load_prompt()
    assert any(s["label"] == "clarify" and "200 francs" in s["text"] for s in prompt["few_shots"])
    assert "noch offen" in prompt["system"] and "auch wenn ein Rechnungsbetrag genannt wird" in prompt["system"]


def test_case_8_regression():
    """Reported 4 Dec: case 8 (Wallis, "wie viel muss ich zahlen", terms unknown, no numbers) must be
    `clarify`. Case 8 stays HELD OUT (it is a measurement case), so the prompt teaches the rule with
    own tuning examples of the same shape instead of the official text."""
    case8 = [r for r in ROWS if r["group"] == "case08"]
    assert case8 and {r["label"] for r in case8} == {"clarify"} and {r["split"] for r in case8} == {"heldout"}
    prompt = load_prompt()
    assert "nennt weder Franchise noch Rechnungsbetrag" in prompt["system"]
    assert "kennt, ändert daran nichts" in prompt["system"]
    shots = [s for s in prompt["few_shots"] if s["label"] == "clarify" and "Franchise und Selbstbehalt" in s["text"]]
    assert len(shots) >= 2 and not any(r["text"] == s["text"] for r in case8 for s in shots)


def test_implicit_recommendation_regression():
    """First held-out run (4 Dec): "Lohnt sich eine hohe Franchise, wenn ich selten zum Arzt gehe?" (r060)
    and its French twin (r061) were routed to `answer`, expected `decline`. They stay held out and are
    not few-shots; the prompt names the rule and has paraphrased tuning examples plus a contrast case."""
    held = {r["id"]: r for r in ROWS if r["split"] == "heldout"}
    assert held["r060"]["text"].startswith("Lohnt sich eine hohe Franchise") and held["r060"]["label"] == "decline"
    assert held["r061"]["label"] == "decline"
    prompt = load_prompt()
    assert "lohnt sich das für mich" in prompt["system"] and "ai-je intérêt" in prompt["system"]
    shots = {s["text"]: s["label"] for s in prompt["few_shots"]}
    assert not {held["r060"]["text"], held["r061"]["text"]} & set(shots)
    assert sum(label == "decline" and "Franchise" in text for text, label in shots.items()) >= 3
    assert shots["Wie funktioniert eine höhere Franchise grundsätzlich?"] == "answer"


def test_models_flag_runs_each_model_and_labels_the_output():
    from src.router import RouterConfig
    from src.router.evaluation import evaluate, summarise, to_markdown
    from tests.test_router import fake_response

    seen = []

    def transport(config, payload):
        seen.append(payload["model"])
        return fake_response("answer", {"answer": 0.9, "clarify": 0.05, "decline": 0.03, "emergency": 0.02})

    config = RouterConfig(api_key="k", base_url="http://gw/v1", model="from-env", medical_rules=False,
                          recommendation_rules=False, input_rules=False)
    for model in ("apertus-v1-5-8b", "apertus-v1-5-70b"):
        records = evaluate("heldout", model, config, transport)
        assert {r["model"] for r in records} == {model}
        assert to_markdown(f"{model} on heldout", summarise(records)).startswith(f"### {model} on heldout")
        assert f"Model **{model}**" in to_markdown(f"{model} on heldout", summarise(records))
    assert set(seen) == {"apertus-v1-5-8b", "apertus-v1-5-70b"} and "from-env" not in seen


def test_smalltalk_s1_to_s10_are_held_out_and_counter_examples_exist():
    """CSS-156/158: the 10 smalltalk sentences are held out; greetings with a question are not smalltalk."""
    held = {r["text"]: r for r in ROWS if r["split"] == "heldout"}
    s = ["was geht", "Was geht ab?", "wie gaht's dir?", "alles klar?", "Hoi zäme", "Merci vielmal!", "Wer bisch du?",
         "ça va?", "Come stai?", "what's up"]
    assert all(held[t]["label"] == "smalltalk" for t in s)
    counter = [r for r in ROWS if "smalltalk-counter" in r["group"]]
    assert {r["split"] for r in counter} == {"tune", "heldout"}
    assert all(r["label"] != "smalltalk" for r in counter)
    assert {"Hoi, was isch d Franchise?", "Merci, und was zahl ich bi 800 Franke?"} <= {r["text"] for r in counter}


def test_summary_counts_questions_swallowed_by_smalltalk():
    s = summarise([rec("answer", "smalltalk", id="lost"), rec("smalltalk", "smalltalk")])
    assert [c["id"] for c in s["swallowed_by_smalltalk"]] == ["lost"]
