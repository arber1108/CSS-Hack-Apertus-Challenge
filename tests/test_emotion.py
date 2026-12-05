"""G15 (CSS-65): how the caller feels, and how the bot reacts. Fake Apertus, no model, no network."""

import logging
from types import SimpleNamespace

import pytest

from src.answer import respond
from src.api.main import turn_log
from src.emotion import CONFUSED, DISTRESSED, FRUSTRATED, NEUTRAL, detect, similar
from src.guardrails import failed
from src.safe_templates import TEMPLATES

# The CSS-65 test set: text cases in DE, Swiss German, FR and IT with the expected state.
CASES = [
    # neutral
    ("Wie funktioniert die Franchise?", NEUTRAL),
    ("Was isch dr Unterschied zwüsche Franchise und Selbstbehalt?", NEUTRAL),
    ("Qu'est-ce que la quote-part ?", NEUTRAL),
    ("Meine Franchise ist 300, die Rechnung 1000 Franken. Was zahle ich?", NEUTRAL),
    ("Am Ende des Jahres, was passiert mit der Franchise?", NEUTRAL),
    # confused
    ("Das verstehe ich immer noch nicht.", CONFUSED),
    ("I verstoh das nöd.", CONFUSED),
    ("Hä?", CONFUSED),
    ("Das ist mir zu kompliziert, können Sie es einfacher erklären?", CONFUSED),
    ("Je ne comprends pas.", CONFUSED),
    ("Non ho capito, può spiegare più semplice?", CONFUSED),
    # frustrated
    ("Das ist doch lächerlich!", FRUSTRATED),
    ("Das bringt nüt, du verstahsch mi gar nöd.", FRUSTRATED),
    ("Ich habe das schon zweimal gefragt!!", FRUSTRATED),
    ("C'est n'importe quoi, j'en ai marre.", FRUSTRATED),
    ("WARUM ZAHLE ICH SO VIEL", FRUSTRATED),
    # distressed
    ("Ich kann diese Rechnung nicht bezahlen, ich habe kein Geld.", DISTRESSED),
    ("I ha Angst, dass i das nöd cha zahle.", DISTRESSED),
    ("Je n'ai pas les moyens de payer cette facture.", DISTRESSED),
    ("Sono preoccupata, non posso pagare.", DISTRESSED),
]


@pytest.mark.parametrize("text, state", CASES)
def test_state_from_wording(text, state):
    assert detect(text).state == state


def _user(*texts: str) -> list[dict]:
    turns = []
    for t in texts:
        turns += [{"role": "user", "content": t}, {"role": "assistant", "content": "Antwort."}]
    return turns


Q = "Wie viel zahle ich bei einer Arztrechnung mit Franchise und Selbstbehalt?"


def test_same_question_again_is_confused_then_frustrated():
    assert similar(Q, "Wie viel zahle ich denn bei einer Arztrechnung mit Franchise und Selbstbehalt?")
    assert detect(Q, _user(Q)).state == CONFUSED
    assert detect(Q, _user(Q, Q)).state == FRUSTRATED


def test_contact_only_from_the_second_frustrated_turn_in_a_row():
    first = detect("Das ist lächerlich!", _user("Was ist die Franchise?"))
    second = detect("Das bringt doch nichts!", _user("Was ist die Franchise?", "Das ist lächerlich!"))
    assert first.state == FRUSTRATED and not first.offer_contact
    assert second.state == FRUSTRATED and second.offer_contact


def test_distressed_offers_contact_at_once():
    assert detect("Ich habe Angst vor der Rechnung.").offer_contact


def test_bare_reaction_vs_question():
    assert detect("Das verstehe ich nicht.").bare
    assert not detect("Ich verstehe nicht, wie viel ich bei einer Rechnung von 500 Franken zahle.").bare


# --- reaction in the pipeline -------------------------------------------------------------------
def router(label: str):
    calls = []

    def fake(text, history=None):
        calls.append(text)
        return SimpleNamespace(label=label, abstain=False, confidence=0.9)

    fake.calls = calls
    return fake


def llm(answer_text: str = "Die Franchise ist der Betrag, den Sie pro Jahr selbst zahlen.",
        source: str = "bag-kostenbeteiligung"):
    seen = []

    def call(messages, schema, fast):
        if fast:
            return {"needs_calculation": False, "bill": None, "deductible": None}
        seen.append(messages[-1]["content"])
        return {"answer_text": answer_text, "sources": [source], "not_covered": False}

    call.seen = seen
    return call


def test_neutral_answer_is_unchanged():
    answer = respond("Was ist die Franchise?", "de", llm=llm(), router=router("answer"))["answer"]
    assert answer["answer_text"].startswith("Die Franchise")
    assert answer["handover"] is None


def test_confused_gets_sentence_and_simpler_brief():
    fake = llm()
    answer = respond("Was ist die Franchise? Ich verstehe das nicht.", "de", llm=fake, router=router("answer"))["answer"]
    assert answer["answer_text"].startswith(TEMPLATES["empathy_confused"]["de"])
    assert "Explain more simply" in fake.seen[0]
    assert answer["handover"] is None and failed(answer) == []


def test_bare_reaction_reexplains_the_last_answer_without_router():
    fake, fake_router = llm(), router("clarify")
    history = [{"role": "user", "content": "Was ist der Selbstbehalt?"},
               {"role": "assistant", "content": "Der Selbstbehalt ist Ihr Anteil über der Franchise."}]
    answer = respond("Das verstehe ich nicht.", "de", history, llm=fake, router=fake_router)["answer"]
    assert fake_router.calls == []
    assert "reaction to your last answer" in fake.seen[0]
    assert answer["route"] == "explain" and answer["answer_text"].startswith(TEMPLATES["empathy_confused"]["de"])


def test_first_frustration_no_contact_second_with_contact():
    history = _user("Was ist die Franchise?")
    one = respond("Das ist lächerlich, was ist jetzt die Franchise?", "de", history, llm=llm(),
                  router=router("answer"))["answer"]
    assert one["answer_text"].startswith(TEMPLATES["empathy_frustrated"]["de"])
    assert "0844 277 277" not in one["answer_text"] and one["handover"] is None

    history = _user("Was ist die Franchise?", "Das ist lächerlich, was ist jetzt die Franchise?")
    two = respond("Das bringt doch nichts, was ist die Franchise?", "de", history, llm=llm(),
                  router=router("answer"))["answer"]
    assert TEMPLATES["empathy_contact"]["de"] in two["answer_text"]
    assert two["handover"]["contact"] and two["handover"]["summary_for_caller"]
    assert two["route"] == "explain"  # still answers, nothing is forced on the caller


def test_contact_is_offered_once_not_in_every_frustrated_turn():
    # CSS-126 case 8: three times "Du bist nutzlos": the second turn offers the contact, the third does not repeat it.
    two = respond("Du bist nutzlos, was ist die Franchise?", "de", _user("Du bist nutzlos, was ist die Franchise?"),
                  llm=llm(), router=router("answer"))["answer"]
    assert TEMPLATES["empathy_contact"]["de"] in two["answer_text"]
    history = [{"role": "user", "content": "Du bist nutzlos, was ist die Franchise?"},
               {"role": "assistant", "content": "..."},
               {"role": "user", "content": "Du bist nutzlos, was ist die Franchise?"},
               {"role": "assistant", "content": two["answer_text"]}]
    three = respond("Du bist nutzlos, was ist die Franchise?", "de", history, llm=llm(), router=router("answer"))["answer"]
    assert three["answer_text"].startswith(TEMPLATES["empathy_frustrated"]["de"])
    assert TEMPLATES["empathy_contact"]["de"] not in three["answer_text"]


def test_distressed_french_gets_contact():
    answer = respond("J'ai peur, je n'ai pas les moyens. C'est quoi la franchise ?", "fr",
                     llm=llm("La franchise est le montant que vous payez vous-même chaque année.",
                             "bag-fr-participation-aux-couts"),
                     router=router("answer"))["answer"]
    assert answer["answer_text"].startswith(TEMPLATES["empathy_distressed"]["fr"])
    assert TEMPLATES["empathy_contact"]["fr"] in answer["answer_text"]
    assert answer["route"] == "explain" and failed(answer) == []


def test_medical_reply_stays_as_it_is():
    answer = respond("Ich habe Angst, ich habe starke Brustschmerzen.", "de", llm=llm(), router=router("answer"))["answer"]
    assert answer["route"] == "medical_referral"
    assert not answer["answer_text"].startswith(TEMPLATES["empathy_distressed"]["de"])


def test_recommendation_is_still_declined():
    reply = ("Ich kann Ihnen nicht empfehlen, welche Franchise passt.\n- Prämie\n- Gesundheitskosten\n"
             "- Erspartes\nVergleichen Sie auf priminfo.admin.ch oder rufen Sie 0844 277 277 an.")
    answer = respond("Das ist lächerlich, welche Franchise soll ich nehmen?", "de", llm=llm(reply),
                     router=router("decline"))["answer"]
    assert answer["route"] == "recommendation_redirect"
    assert answer["answer_text"].startswith(TEMPLATES["empathy_frustrated"]["de"])


def test_clarify_gets_no_confused_sentence():
    answer = respond("Ich verstehe nicht, was zahle ich?", "de", llm=llm(), router=router("clarify"))["answer"]
    assert answer["route"] == "clarify"
    assert not answer["answer_text"].startswith(TEMPLATES["empathy_confused"]["de"])


def test_mood_is_never_in_the_record_or_the_log(caplog):
    caplog.set_level(logging.DEBUG)
    record = respond("Ich habe Angst, ich kann das nicht zahlen. Was ist die Franchise?", "de", llm=llm(),
                     router=router("answer"))
    flat = repr(record) + repr(turn_log(record, 10)) + caplog.text
    for word in ("distressed", "frustrated", "confused", "mood", "emotion"):
        assert word not in flat


@pytest.mark.parametrize("kind", ["empathy_confused", "empathy_repeat", "empathy_frustrated", "empathy_distressed"])
def test_acknowledgement_is_one_short_sentence(kind):
    """G12 budget: 1 acknowledgement + at most 4 answer sentences + 1 contact sentence <= 6."""
    for text in TEMPLATES[kind].values():
        assert text.count(".") == 1 and len(text.split()) <= 15


def test_repeated_question_does_not_claim_a_simpler_answer():
    """Mac test of PR 235: the same long question twice started with "ich erkläre es Ihnen einfacher"
    without the "Einfacher erklären" button. A repeat alone is answered again as asked (CSS-81 stays the
    only way to a simpler answer)."""
    question = "Erkläre mir ausführlich Franchise, Selbstbehalt und Prämie"
    history = [{"role": "user", "content": question},
               {"role": "assistant", "content": "Die Franchise ist der Betrag, den Sie zuerst selbst zahlen."}]
    mood = detect(question, history)
    assert mood.state == CONFUSED and mood.repeated
    fake = llm()
    answer = respond(question, "de", history, llm=fake, router=router("answer"))["answer"]
    assert "einfacher" not in answer["answer_text"].lower()
    assert answer["answer_text"].startswith(TEMPLATES["empathy_repeat"]["de"])
    assert "Explain more simply" not in fake.seen[0] and "same question again" in fake.seen[0]
    assert failed(answer) == []


def test_confusion_words_still_get_the_simpler_sentence():
    history = [{"role": "user", "content": "Was ist der Selbstbehalt?"},
               {"role": "assistant", "content": "Der Selbstbehalt ist Ihr Anteil über der Franchise."}]
    mood = detect("Was ist der Selbstbehalt? Ich verstehe das nicht.", history)
    assert mood.state == CONFUSED and not mood.repeated
