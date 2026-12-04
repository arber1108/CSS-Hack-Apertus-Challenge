# /// script
# requires-python = ">=3.11"
# dependencies = ["httpx", "trafilatura>=1.9", "pypdf"]
# ///
"""Build the voicebot's knowledge base from official public sources.

Downloads every source in SOURCES, extracts the main text (HTML or PDF) and writes one
Markdown file per source to src/knowledge/, with a front matter that carries the URL and the
retrieval date, so that every answer can cite where it comes from. Also writes index.json.

Run from the repo root:
    uv run scripts/build_knowledge.py            # all sources
    uv run scripts/build_knowledge.py --only bag-kostenbeteiligung
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
from datetime import date
from pathlib import Path

import httpx
import trafilatura
from pypdf import PdfReader

OUT_DIR = Path("src/knowledge")
USER_AGENT = "HackApertus-Basel-CSS-Voicebot/0.1 (knowledge base builder; hackathon prototype)"

# Keep this list small and on topic: every page here ends up in the model's context.
# topic: what the questions in data/data_description.md need it for.
SOURCES: list[dict[str, str]] = [
    {
        "id": "bag-kostenbeteiligung",
        "url": "https://www.bag.admin.ch/de/krankenversicherung-kostenbeteiligung-fuer-in-der-schweiz-wohnhafte-versicherte",
        "lang": "de",
        "topic": "Franchise, Selbstbehalt, Spitalbeitrag, Höchstbetrag (Fragen 1-6, 8, 9)",
    },
    {
        "id": "bag-wahlfranchisen",
        "url": "https://www.bag.admin.ch/de/krankenversicherung-wahlfranchisen",
        "lang": "de",
        "topic": "Ordentliche und wählbare Franchisen (Frage 7: Faktoren statt Empfehlung)",
    },
    {
        "id": "bag-praemien-kostenbeteiligung",
        "url": "https://www.bag.admin.ch/de/krankenversicherung-praemien-und-kostenbeteiligung",
        "lang": "de",
        "topic": "Überblick Prämien und Kostenbeteiligung",
    },
    {
        "id": "bag-selbstbehalt-arzneimittel",
        "url": "https://www.bag.admin.ch/de/differenzierter-selbstbehalt-bei-arzneimitteln",
        "lang": "de",
        "topic": "Selbstbehalt 10 % / erhöhter Selbstbehalt bei Arzneimitteln",
    },
    {
        "id": "bag-faq-praemien-kosten",
        "url": "https://www.bag.admin.ch/de/praemien-und-kosten-antworten-auf-haeufige-fragen",
        "lang": "de",
        "topic": "Häufige Fragen, Versicherungsmodelle, Links zu priminfo.ch",
    },
    {
        "id": "bag-wichtigste-in-kuerze",
        "url": "https://www.bag.admin.ch/de/krankenversicherung-das-wichtigste-in-kuerze",
        "lang": "de",
        "topic": "Grundlagen der Grundversicherung",
    },
    {
        "id": "bag-faq-kostenbeteiligung-2022",
        "url": "https://www.bag.admin.ch/dam/bag/de/dokumente/kuv-aufsicht/krankenversicherung/faq-kostenbeteiligung.pdf.download.pdf/faq-kostenbeteiligung-d-2022.pdf",
        "lang": "de",
        "topic": "FAQ Kostenbeteiligung (PDF, Stand 2022: Jahr bei Antworten nennen)",
    },
    # TODO: add by hand, these pages need a browser or the URL is not confirmed yet:
    # - KVG Art. 64 and KVV (fedlex.admin.ch renders with JavaScript: copy the articles as text)
    # - CSS page on Franchise/Selbstbehalt (css.ch)
    # - French versions of the BAG pages for the French questions (03, 04)
]


def extract_html(html: str, url: str) -> tuple[str, str]:
    text = trafilatura.extract(
        html,
        url=url,
        output_format="markdown",
        include_comments=False,
        include_tables=True,
        include_links=False,
        favor_precision=True,
    )
    meta = trafilatura.extract_metadata(html)
    title = (meta.title if meta and meta.title else "").strip()
    return title, (text or "").strip()


def extract_pdf(content: bytes) -> tuple[str, str]:
    reader = PdfReader(io.BytesIO(content))
    pages = [(page.extract_text() or "").strip() for page in reader.pages]
    title = (reader.metadata.title if reader.metadata and reader.metadata.title else "").strip()
    return title, "\n\n".join(p for p in pages if p)


def front_matter(fields: dict[str, str]) -> str:
    lines = ["---"]
    for key, value in fields.items():
        lines.append(f"{key}: {json.dumps(value, ensure_ascii=False)}")
    lines.append("---")
    return "\n".join(lines)


def build(source: dict[str, str], client: httpx.Client, today: str) -> dict[str, str]:
    response = client.get(source["url"])
    response.raise_for_status()
    is_pdf = "pdf" in response.headers.get("content-type", "") or source["url"].endswith(".pdf")
    title, text = extract_pdf(response.content) if is_pdf else extract_html(response.text, source["url"])
    if len(text) < 200:
        raise ValueError(f"only {len(text)} characters extracted: check the page by hand")

    entry = {
        "id": source["id"],
        "title": title or source["id"],
        "url": source["url"],
        "lang": source["lang"],
        "topic": source["topic"],
        "retrieved_at": today,
        "format": "pdf" if is_pdf else "html",
        "sha256": hashlib.sha256(text.encode()).hexdigest()[:16],
    }
    path = OUT_DIR / f"{source['id']}.md"
    heading = "" if text.startswith("# ") else f"# {entry['title']}\n\n"
    path.write_text(f"{front_matter(entry)}\n\n{heading}{text}\n", encoding="utf-8")
    entry["file"] = path.name
    entry["chars"] = str(len(text))
    return entry


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", help="build only the source with this id")
    args = parser.parse_args()

    sources = [s for s in SOURCES if not args.only or s["id"] == args.only]
    if not sources:
        print(f"no source with id {args.only!r}", file=sys.stderr)
        return 2

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    today = date.today().isoformat()
    index_path = OUT_DIR / "index.json"
    index = {e["id"]: e for e in json.loads(index_path.read_text())} if index_path.exists() else {}

    failed = []
    with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=30, follow_redirects=True) as client:
        for source in sources:
            try:
                entry = build(source, client, today)
                index[entry["id"]] = entry
                print(f"ok    {entry['id']:<34} {entry['chars']:>7} chars")
            except Exception as error:  # report every failure, keep going
                failed.append(source["id"])
                print(f"FAIL  {source['id']:<34} {error}", file=sys.stderr)

    index_path.write_text(json.dumps(list(index.values()), ensure_ascii=False, indent=2) + "\n")
    print(f"\n{len(sources) - len(failed)}/{len(sources)} sources written to {OUT_DIR}/")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
