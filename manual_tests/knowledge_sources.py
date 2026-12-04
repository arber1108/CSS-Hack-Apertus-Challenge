"""Manual test page for adding knowledge sources (scripts/build_knowledge.py).

Run: uv run --with httpx --with trafilatura --with pypdf python -m manual_tests.knowledge_sources
Previews what a new line in scripts/knowledge_urls.txt would produce: the same front matter and
Markdown the build script writes to src/knowledge/<id>.md. Writes nothing.
"""

from datetime import date

from manual_tests._serve import Field, serve
from scripts.build_knowledge import CURATED, client, extract, load_url_list, render

FIELDS = [
    Field("id", "id", "text", "bag-wahlfranchisen", "becomes src/knowledge/<id>.md"),
    Field("lang", "lang", "text", "de", "de, fr or it"),
    Field("url", "url", "text", "https://www.bag.admin.ch/de/krankenversicherung-wahlfranchisen", "page or PDF"),
    Field("topic", "topic", "text", "Ordentliche und wählbare Franchisen (Frage 7)", "what the bot needs it for"),
]

PRESETS = {
    "Existing: BAG Wahlfranchisen (de)": {
        "id": "bag-wahlfranchisen", "lang": "de",
        "url": "https://www.bag.admin.ch/de/krankenversicherung-wahlfranchisen",
        "topic": "Ordentliche und wählbare Franchisen (Frage 7)",
    },
    "Existing: BAG Kostenbeteiligung (de)": {
        "id": "bag-kostenbeteiligung", "lang": "de",
        "url": "https://www.bag.admin.ch/de/krankenversicherung-kostenbeteiligung-fuer-in-der-schweiz-wohnhafte-versicherte",
        "topic": "Franchise, Selbstbehalt, Höchstbetrag",
    },
    "Error: curated id": {"id": "css-kostenbeteiligung", "lang": "de", "url": "https://www.css.ch/", "topic": "x"},
    "Error: bad language": {"id": "x", "lang": "en", "url": "https://www.bag.admin.ch/", "topic": "x"},
}


def run(inputs: dict) -> dict:
    source = {k: str(inputs.get(k, "")).strip() for k in ("id", "lang", "url", "topic")}
    if source["lang"] not in {"de", "fr", "it"}:
        raise ValueError("lang must be de, fr or it")
    if source["id"] in {c["id"] for c in CURATED}:
        raise ValueError(f"{source['id']} is curated by hand; the script never overwrites it")
    listed = {s["id"]: s for s in load_url_list()}
    with client() as http:
        entry, text = extract(source, http, date.today().isoformat())
    md = render(entry, text)
    return {
        "line for scripts/knowledge_urls.txt": f"{source['id']}  {source['lang']}  {source['url']}  {source['topic']}",
        "already in the list": source["id"] in listed,
        "file": f"src/knowledge/{source['id']}.md",
        "chars": len(text),
        "preview (first 1500 chars)": md[:1500],
    }


if __name__ == "__main__":
    serve(
        "Manual test: add a knowledge source",
        FIELDS,
        run,
        PRESETS,
        intro="Fetches a page and shows the Markdown file build_knowledge.py would write. "
        "Nothing is saved. If it looks clean, add the line to scripts/knowledge_urls.txt and run "
        "uv run scripts/build_knowledge.py --new",
    )
