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
USER_AGENT = "Mozilla/5.0 (compatible; HackApertus-Basel-CSS-Voicebot/0.1; knowledge base builder for a hackathon prototype)"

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
        "id": "css-berechnung-kostenbeteiligung",
        "url": "https://consent-rm1.css.ch/content/dam/css/de/documents/privatkunden/richtig-versichert/96_d_berechnung_kostenbeteiligung.pdf",
        "lang": "de",
        "topic": "Rechenbeispiele; Behandlungsdatum massgebend, Art. 103 Abs. 3 KVV (Frage 6)",
    },
    # --- Curated by hand (format "browser" or "manual" in the front matter) ---
    # These files are edited on purpose: navigation removed, and CSS's own deductible
    # recommendations and premium tables left out, because the bot must not recommend.
    # The script keeps them as they are and only lists them in index.json.
    {"id": "law-kvg-art-64", "url": "https://www.fedlex.admin.ch/eli/cc/1995/1328_1328_1328/de#art_64", "lang": "de", "topic": "KVG Art. 64", "curated": True},
    {"id": "law-kvv-art-93-103-104", "url": "https://www.fedlex.admin.ch/eli/cc/1995/3867_3867_3867/de#art_103", "lang": "de", "topic": "KVV Art. 93, 103, 104", "curated": True},
    {"id": "css-kostenbeteiligung", "url": "https://www.css.ch/de/privatkunden/richtig-versichert/gut-zu-wissen/kostenbeteiligung.html", "lang": "de", "topic": "CSS Kostenbeteiligung", "curated": True},
    {"id": "css-krankenkasse-erklaert", "url": "https://www.css.ch/de/privatkunden/richtig-versichert/gut-zu-wissen/versicherungstipps/krankenkasse-erklaert.html", "lang": "de", "topic": "CSS Krankenkasse erklärt", "curated": True},
    {"id": "css-kontakt-medizinischer-rat", "url": "https://www.css.ch/de/privatkunden/meine-gesundheit/beratung/medizinischer-rat-24h.html", "lang": "de", "topic": "CSS Kontaktkanäle", "curated": True},
    {"id": "bag-fr-participation-aux-couts", "url": "https://www.bag.admin.ch/fr/assurance-maladie-participation-aux-couts-pour-assures-domicilies-en-suisse", "lang": "fr", "topic": "BAG participation aux coûts", "curated": True},
    {"id": "css-fr-participation-couts", "url": "https://www.css.ch/fr/clients-prives/bien-assure/bon-a-savoir/participation-couts.html", "lang": "fr", "topic": "CSS participation aux coûts", "curated": True},
    # CSS-15: official BAG Priminfo FAQ (plain-language cost sharing, DE/FR/IT) and franchise factors
    {"id": "priminfo-faq-kostenbeteiligung", "url": "https://www.priminfo.admin.ch/de/faq", "lang": "de", "topic": "BAG FAQ Kostenbeteiligung: Behandlungsdatum, Jahreswechsel (Frage 6)", "curated": True},
    {"id": "priminfo-fr-faq-participation-couts", "url": "https://www.priminfo.admin.ch/fr/faq", "lang": "fr", "topic": "OFSP FAQ participation aux coûts (Frage 6)", "curated": True},
    {"id": "priminfo-it-faq-partecipazione-costi", "url": "https://www.priminfo.admin.ch/it/faq", "lang": "it", "topic": "UFSP FAQ partecipazione ai costi (Frage 6)", "curated": True},
    {"id": "priminfo-franchise-faktoren", "url": "https://www.priminfo.admin.ch/de/sparen/grundversicherung", "lang": "de", "topic": "BAG Franchise wählen: neutrale Faktoren (Frage 7)", "curated": True},
    {"id": "priminfo-fr-franchise-facteurs", "url": "https://www.priminfo.admin.ch/fr/sparen/grundversicherung", "lang": "fr", "topic": "OFSP choisir sa franchise: facteurs (Frage 7)", "curated": True},
    {"id": "priminfo-it-franchigia-fattori", "url": "https://www.priminfo.admin.ch/it/sparen/grundversicherung", "lang": "it", "topic": "UFSP scegliere la franchigia: fattori (Frage 7)", "curated": True},
    {"id": "css-fr-contact", "url": "https://www.css.ch/fr/clients-prives/vite-regle/contact.html", "lang": "fr", "topic": "CSS contact et conseil médical (Frage 10)", "curated": True},
    {"id": "css-it-contatto", "url": "https://www.css.ch/it/clienti-privati/presto-fatto/contatto.html", "lang": "it", "topic": "CSS contatto e consulenza medica (Frage 10)", "curated": True},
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
    for source in [s for s in sources if s.get("curated")]:
        path = OUT_DIR / f"{source['id']}.md"
        if path.exists():
            head = path.read_text(encoding="utf-8").split("\n---\n", 1)[0].removeprefix("---\n")
            entry = {k: json.loads(v) for k, _, v in (line.partition(": ") for line in head.splitlines())}
            entry["file"] = path.name
            index[source["id"]] = entry
            print(f"kept  {source['id']:<34} curated by hand")
        else:
            failed.append(source["id"])
            print(f"MISS  {source['id']:<34} curated file missing", file=sys.stderr)
    sources = [s for s in sources if not s.get("curated")]

    with httpx.Client(headers={"User-Agent": USER_AGENT, "Accept-Language": "de-CH,de;q=0.9,fr;q=0.8,en;q=0.7"}, timeout=30, follow_redirects=True) as client:
        for source in sources:
            try:
                entry = build(source, client, today)
                index[entry["id"]] = entry
                print(f"ok    {entry['id']:<34} {entry['chars']:>7} chars")
            except Exception as error:  # report every failure, keep going
                failed.append(source["id"])
                print(f"FAIL  {source['id']:<34} {error}", file=sys.stderr)

    index_path.write_text(json.dumps(list(index.values()), ensure_ascii=False, indent=2) + "\n")
    print(f"\n{len(index)} sources in {OUT_DIR}/, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
