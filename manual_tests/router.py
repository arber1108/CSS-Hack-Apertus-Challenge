"""Manual test page for the Apertus router (src/router).

Run: uv run python -m manual_tests.router        (needs LLM_API_KEY in .env)
Calls `route`, the same entry point the app uses. Pick a preset or type a sentence; the optional
fields show the follow-up behaviour. For the full demo page: docs/router.md.
"""

from manual_tests._serve import Field, serve
from src.router import route

FIELDS = [
    Field("text", "Kundensatz (text)", "textarea", "Welche Franchise söll ich näh?", "German, French or Swiss German"),
    Field("last_bot", "Letzte Bot-Frage (optional)", "text", "", "e.g. «Wie hoch ist Ihre Franchise?»"),
    Field("last_user", "Letzte Kunden-Äusserung davor (optional)", "text", ""),
    Field("model", "Modell (optional)", "text", "", "empty = ROUTER_MODEL; try apertus-v1-5-70b"),
]


def run(inputs: dict) -> dict:
    from src.router import RouterConfig

    history = []
    if inputs.get("last_user"):
        history.append({"role": "user", "content": inputs["last_user"]})
    if inputs.get("last_bot"):
        history.append({"role": "assistant", "content": inputs["last_bot"]})
    config = RouterConfig.from_env()
    if inputs.get("model"):
        config = config.with_model(inputs["model"])
    return route(inputs["text"], history, config=config).to_dict()


PRESETS = {
    "answer: Unterschied": {"text": "Was ist der Unterschied zwischen Franchise und Selbstbehalt?"},
    "clarify: Rechnung ohne Angaben": {"text": "I han e Rächnig übercho, wie viel muess ich zahle?"},
    "decline: Franchise (SG)": {"text": "Welche Franchise söll ich näh?"},
    "emergency: Brustschmerzen": {"text": "I han starchi Brustschmärze und chum nüme zu Luft"},
    "answer mit Verlauf": {"text": "Meini Franchise isch 300.", "last_user": "Was zahle ich bei 1000 Franken?",
                           "last_bot": "Wie hoch ist Ihre Franchise?"},
}

if __name__ == "__main__":
    serve("Manual test: Apertus router", FIELDS, run, PRESETS,
          intro="Sorts one customer sentence into answer / clarify / decline / emergency.")
