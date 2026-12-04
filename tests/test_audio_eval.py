"""Audio eval helpers (src/audio_eval.py) without models or audio decoding."""

from src.audio_eval import answer_score, normalise, official_audio_cases, stt_score, synthetic_audio_cases, wer


def test_normalise_treats_digit_groups_and_case_alike():
    assert normalise("1’000 Franken!") == normalise("1000 franken")


def test_wer_zero_for_same_text_and_one_for_empty():
    assert wer("Was ist die Franchise", "was ist die franchise?") == 0
    assert wer("Was ist die Franchise", "") >= 1


def test_amounts_count_words_and_digits_the_same():
    case = {"reference": "Eine Rechnung über eintausendvierhundert Franken und fünfhundert Franken Franchise"}
    assert stt_score(case, "Rechnung über 1400 Franken, Franchise 500 Franken")["amounts_ok"]
    assert not stt_score(case, "Rechnung über 400 Franken, Franchise 500 Franken")["amounts_ok"]


def test_synthetic_cases_found_for_existing_files():
    ids = {c["id"] for c in synthetic_audio_cases()}
    assert {"SYN-DE-01", "SYN-EDGE-01"} <= ids
    assert all(c["audio"].exists() for c in synthetic_audio_cases())


def test_official_cases_found():
    assert len(official_audio_cases()) == 10


def test_missing_answer_fails():
    assert answer_score({"expected_behaviour": "answer"}, "x", None)["passed"] is False
