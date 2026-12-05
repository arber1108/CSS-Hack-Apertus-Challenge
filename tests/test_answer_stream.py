"""Streaming of the answer (CSS-62, CSS-95): sentence gate, JSON reader, and respond() with a fake stream."""

import json

from src.answer import respond
from src.answer_stream import AnswerTextReader, SentenceGate, complete_part, read_stream, sse_chunks
from src.guardrails import failed
from tests.test_answer import CALC_T2, GOOD_T2, T2, llm, router


def chunks(obj: dict, size: int = 7):
    raw = json.dumps(obj, ensure_ascii=False)
    return [raw[i:i + size] for i in range(0, len(raw), size)]


def test_reader_decodes_answer_text_while_written():
    reader = AnswerTextReader()
    raw = '{"answer_text": "Zeile 1\\nCHF\\u00a0300 \\"x\\"", "sources": []}'
    seen = [reader.feed(ch) for ch in raw]
    assert seen[-1] == 'Zeile 1\nCHF 300 "x"'
    assert seen[10] == ""  # key not complete yet
    assert all(b.startswith(a) for a, b in zip(seen, seen[1:]))  # only grows, never an unfinished escape


def test_complete_part_cuts_at_the_last_finished_sentence():
    assert complete_part("Erster Satz. Zweiter Sa") == "Erster Satz."
    assert complete_part("Noch kein Ende") == ""
    assert complete_part("Intro\n- Punkt eins\n- Punkt") == "Intro\n- Punkt eins"


def gate(shown, **kw):
    return SentenceGate(shown.append, allowed_sources=["bag-kostenbeteiligung"], transcript="Franchise 300", **kw)


def test_gate_shows_only_complete_sentences():
    shown = []
    g = gate(shown)
    g.offer("Die Franchise ist ein fester Betrag.")  # no trailing space yet: not complete
    assert shown == []
    g.offer("Die Franchise ist ein fester Betrag. Sie zahlen")
    assert shown == ["Die Franchise ist ein fester Betrag."]
    g.offer("Die Franchise ist ein fester Betrag. Sie zahlen zuerst alles. Dann")
    assert shown[-1] == "Die Franchise ist ein fester Betrag. Sie zahlen zuerst alles."
    g.offer("Die Franchise ist ein fester Betrag. Sie zahlen zuerst alles. Dann 10 %.", complete=True)
    assert shown[-1].endswith("Dann 10 %.")  # the closing quote ends the last sentence


def test_gate_stops_at_a_recommendation_and_never_shows_it():
    shown = []
    g = gate(shown)
    g.offer("Die Franchise ist ein fester Betrag. Ich empfehle Ihnen die Franchise 2500. Danach")
    assert shown == []  # the whole prefix is checked, the bad sentence blocks it
    g.offer("Die Franchise ist ein fester Betrag. Ich empfehle Ihnen die Franchise 2500. Danach mehr. Und mehr. X")
    assert shown == [] and g.stopped and "C-REC" in g.failed


def test_gate_stops_at_an_invented_amount():
    shown = []
    g = gate(shown)
    g.offer("Sie zahlen CHF 999 selbst. Mehr")
    assert shown == [] and g.failed == ["C-NUM"]


def test_gate_stops_at_a_source_label_and_a_wrong_used_up_sentence():
    shown = []
    g = gate(shown)
    g.offer("Die Franchise ist ein fester Betrag. Quelle: BAG FAQ. Mehr")
    assert shown == [] and g.failed == ["C-DOC"]
    shown = []
    g = gate(shown, calculator_output={"deductible_remaining": "0.00", "copay_cap_remaining": "630.00"})
    g.offer("Die Franchise ist noch nicht ausgeschöpft. Mehr")
    assert shown == [] and g.failed == ["C-PAID"]


def test_gate_prefix_is_shown_first():
    shown = []
    g = SentenceGate(shown.append, prefix="Das tut mir leid.")
    g.start()
    g.offer("Ein Satz. Rest")
    assert shown == ["Das tut mir leid.", "Das tut mir leid. Ein Satz."]


def test_read_stream_returns_the_whole_reply():
    shown = []
    reply = read_stream(chunks(GOOD_T2), gate(shown))
    assert json.loads(reply)["sources"] == ["bag-kostenbeteiligung"]


def test_sse_chunks_reads_deltas():
    lines = ['data: {"choices":[{"delta":{"content":"Hal"}}]}', "", 'data: {"choices":[{"delta":{}}]}',
             'data: {"choices":[{"delta":{"content":"lo"}}]}', "data: [DONE]"]
    assert "".join(sse_chunks(iter(lines))) == "Hallo"


def run(answer: dict, *later: dict):
    shown, calls = [], []

    def stream(messages, schema):
        calls.append(1)
        yield from chunks(answer)

    fake = llm(CALC_T2, *(later or (answer,)))
    record = respond(T2, "de", llm=fake, router=router("answer"), on_text=shown.append, stream=stream)
    return record, shown, calls, fake


def test_respond_streams_a_good_answer_and_returns_the_checked_one():
    record, shown, calls, fake = run(GOOD_T2)
    answer = record["answer"]
    assert len(calls) == 1 and shown and fake.seen["answer"] == []  # one streamed call, no second 70B call
    assert shown[-1].startswith("Zuerst zahlen Sie die Franchise von CHF 300.")
    assert shown[-1] == GOOD_T2["answer_text"]  # the last sentence too, once the JSON string is closed
    assert answer["answer_text"].startswith(shown[-1])
    assert answer["calculation"] and answer["sources"]
    step = next(t for t in record["timings"] if t["step"] == "70b")
    assert 0 <= step["first_s"] <= step["s"]


def test_respond_never_shows_a_wrong_sentence():
    bad = {**GOOD_T2, "answer_text": "Zuerst zahlen Sie CHF 300. Sie zahlen dann CHF 999 selbst."}
    record, shown, _, _ = run(bad, GOOD_T2)
    assert all("999" not in s for s in shown)
    assert "999" not in record["answer"]["answer_text"]  # the regenerated answer is the checked one


def test_wrong_source_after_streaming_ends_in_the_fixed_template():
    """CSS-95: the sources are only known when the JSON is complete. The streamed sentences passed the
    sentence checks, but a source that was not in the prompt (C-SRC, G3) turns the final answer into
    the fixed handover template, which replaces the streamed text."""
    wrong = {**GOOD_T2, "sources": ["invented-source"]}
    record, shown, _, _ = run(wrong, GOOD_T2)
    answer = record["answer"]
    assert shown  # the sentences themselves were fine and were shown
    assert answer["route"] == "handover" and answer["handover"]["reason"] == "no_source"
    assert not answer["answer_text"].startswith(shown[-1])
    assert failed(answer) == []


def test_too_long_draft_after_streaming_ends_in_a_short_answer():
    long_text = GOOD_T2["answer_text"] + " " + " ".join(["Die Franchise gilt pro Kalenderjahr."] * 40)
    long = {**GOOD_T2, "answer_text": long_text}
    record, shown, _, _ = run(long, GOOD_T2)
    answer = record["answer"]
    assert shown and failed(answer) == []
    assert len(answer["answer_text"]) < len(long_text)


def test_second_draft_sends_reset_before_the_call():
    """CSS-98: a draft that fails a check is written again (not streamed); the client is told first."""
    bad = {**GOOD_T2, "answer_text": "Zuerst zahlen Sie CHF 300. Sie zahlen dann CHF 999 selbst."}
    events, calls = [], []

    def stream(messages, schema):
        calls.append(1)
        yield from chunks(bad)

    base = llm(CALC_T2, GOOD_T2)

    def fake(messages, schema, fast):
        if not fast:
            events.append("second call")
        return base(messages, schema, fast)

    record = respond(T2, "de", llm=fake, router=router("answer"), stream=stream,
                     on_text=lambda t: events.append(f"text {t}"), on_reset=lambda: events.append("reset"))
    assert events[0].startswith("text Zuerst zahlen Sie CHF 300.")
    assert events[-2:] == ["reset", "second call"]
    assert record["answer"]["answer_text"] == GOOD_T2["answer_text"]


def test_good_draft_sends_no_reset():
    resets = []
    record, *_ = run(GOOD_T2)
    respond(T2, "de", llm=llm(CALC_T2, GOOD_T2), router=router("answer"), on_text=lambda t: None,
            stream=lambda m, s: iter(chunks(GOOD_T2)), on_reset=lambda: resets.append(1))
    assert resets == [] and record["answer"]["route"] == "calculate"


def test_fixed_reply_streams_nothing():
    shown = []
    record = respond("Ich habe Brustschmerzen und Atemnot", "de", llm=llm(), router=router("answer"),
                     on_text=shown.append, stream=lambda m, s: iter(()))
    assert shown == [] and record["answer"]["route"] == "medical_referral"


def test_respond_without_stream_is_unchanged():
    fake = llm(CALC_T2, GOOD_T2)
    assert respond(T2, "de", llm=fake, router=router("answer"))["answer"]["route"] == "calculate"
