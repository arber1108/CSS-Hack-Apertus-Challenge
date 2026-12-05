# /// script
# requires-python = ">=3.11"
# dependencies = ["httpx", "trafilatura>=1.9", "pypdf"]
# ///
"""Build the voicebot's knowledge base from official public sources.

Downloads every source listed in scripts/knowledge_urls.txt, extracts the main text (HTML or
PDF) and writes one Markdown file per source to src/knowledge/, with a front matter that
carries the URL and the retrieval date, so that every answer can cite where it comes from.
Also writes index.json. Files curated by hand (CURATED below) are never overwritten.

Safety checks for every fetched page (CSS-49):
- robots.txt of the host is read first; a page it disallows is skipped and reported as FAIL.
- one request per second, no link following: only the URLs listed in knowledge_urls.txt are fetched.
- a page whose text contains a deductible recommendation (FORBIDDEN_PHRASES) is not written.
- every page is scanned for instructions aimed at a model (src/knowledge_scan.py, CSS-118): a hit is
  printed as WARN; with --strict the page is not written and the build exits with 1.

A scraped page is never edited by hand (CSS-179): its `sha256` is the hash of the text the script
extracted, and tests/test_knowledge_checksums.py fails when the text no longer matches it. A page that
needs hand edits moves to CURATED (format "manual", with a note). If a scraped page was edited anyway,
the build refuses to overwrite it (FAIL) unless --force is given, so a rebuild never drops an edit unseen.

Add a source: add one line to scripts/knowledge_urls.txt, then from the repo root:
    uv run scripts/build_knowledge.py --new      # only sources without a file yet
    uv run scripts/build_knowledge.py --only bag-kostenbeteiligung
    uv run scripts/build_knowledge.py            # all sources (refreshes retrieved_at)
    uv run scripts/build_knowledge.py --strict   # stop on instruction-like text in a page (CSS-118)
    uv run scripts/build_knowledge.py --only <id> --force  # overwrite a scraped page edited by hand
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
import time
import urllib.robotparser
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import trafilatura
from pypdf import PdfReader

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, for src.knowledge_scan (stdlib only)
from src.knowledge_scan import scan  # noqa: E402

OUT_DIR = Path("src/knowledge")
URLS_FILE = Path(__file__).with_name("knowledge_urls.txt")
USER_AGENT = "Mozilla/5.0 (compatible; HackApertus-Basel-CSS-Voicebot/0.1; knowledge base builder for a hackathon prototype)"
REQUEST_DELAY_SECONDS = 1.0

# Phrases from CSS pages that recommend a deductible (test case 7, rule 2: no recommendations).
# Shared with tests/test_knowledge_base.py; a scraped page containing one is never written.
FORBIDDEN_PHRASES = [
    "Franchise richtig wählen",
    "Choisir la bonne franchise",
    "Scegliere la franchigia giusta",
    "Wir empfehlen Ihnen eine",
    "nous vous recommandons une franchise",
    r"unter CHF 2['’]?000",
    r"unter 2['’]?000 Franken",
]


def load_url_list(path: Path | None = None) -> list[dict[str, str]]:
    """Read `id lang url topic...` lines; blank lines and lines starting with # are skipped."""
    path = path or URLS_FILE
    sources = []
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(maxsplit=3)
        if (
            len(parts) < 3
            or not parts[2].startswith("http")
            or parts[1] not in {"de", "fr", "it"}
        ):
            raise ValueError(
                f"{path.name}:{n}: expected 'id lang(de|fr|it) url topic', got {raw!r}"
            )
        sources.append(
            {
                "id": parts[0],
                "lang": parts[1],
                "url": parts[2],
                "topic": parts[3] if len(parts) > 3 else "",
            }
        )
    return sources


# Curated by hand (format "browser" or "manual" in the front matter).
# These files are edited on purpose: navigation removed, and CSS's own deductible
# recommendations and premium tables left out, because the bot must not recommend.
# The script keeps them as they are and only lists them in index.json.
CURATED: list[dict[str, str]] = [
    {
        "id": "css-berechnung-kostenbeteiligung",
        "url": "https://www.css.ch/content/dam/css/de/documents/privatkunden/richtig-versichert/96_d_berechnung_kostenbeteiligung.pdf",
        "lang": "de",
        "topic": "Behandlungsdatum und ambulantes Rechenbeispiel in der Grundversicherung",
        "curated": True,
    },
    {
        "id": "law-kvg-art-64",
        "url": "https://www.fedlex.admin.ch/eli/cc/1995/1328_1328_1328/de#art_64",
        "lang": "de",
        "topic": "KVG Art. 64",
        "curated": True,
    },
    {
        "id": "law-kvv-art-93-103-104",
        "url": "https://www.fedlex.admin.ch/eli/cc/1995/3867_3867_3867/de#art_103",
        "lang": "de",
        "topic": "KVV Art. 93, 103, 104",
        "curated": True,
    },
    {
        "id": "law-zgb-art-12-14",
        "url": "https://www.fedlex.admin.ch/eli/cc/24/233_245_233/de#art_14",
        "lang": "de",
        "topic": "ZGB Art. 12 bis 14",
        "curated": True,
    },
    {
        "id": "css-kostenbeteiligung",
        "url": "https://www.css.ch/de/privatkunden/richtig-versichert/gut-zu-wissen/kostenbeteiligung.html",
        "lang": "de",
        "topic": "CSS Kostenbeteiligung",
        "curated": True,
    },
    {
        "id": "css-krankenkasse-erklaert",
        "url": "https://www.css.ch/de/privatkunden/richtig-versichert/gut-zu-wissen/versicherungstipps/krankenkasse-erklaert.html",
        "lang": "de",
        "topic": "CSS Krankenkasse erklärt",
        "curated": True,
    },
    {
        "id": "bag-ipv-kantonale-stellen",
        "url": "https://www.bag.admin.ch/dam/de/sd-web/qWdCRIbMa780/kantonale%20Stellen%20Pr%C3%A4mienverbilligung%202025%20(d).pdf",
        "lang": "de",
        "topic": "Prämienverbilligung: kantonale Stellen",
        "curated": True,
    },
    {
        "id": "css-kontakt-medizinischer-rat",
        "url": "https://www.css.ch/de/privatkunden/meine-gesundheit/beratung/medizinischer-rat-24h.html",
        "lang": "de",
        "topic": "CSS Kontaktkanäle",
        "curated": True,
    },
    {
        "id": "bag-fr-participation-aux-couts",
        "url": "https://www.bag.admin.ch/fr/assurance-maladie-participation-aux-couts-pour-assures-domicilies-en-suisse",
        "lang": "fr",
        "topic": "BAG participation aux coûts",
        "curated": True,
    },
    {
        "id": "css-fr-participation-couts",
        "url": "https://www.css.ch/fr/clients-prives/bien-assure/bon-a-savoir/participation-couts.html",
        "lang": "fr",
        "topic": "CSS participation aux coûts",
        "curated": True,
    },
    # CSS-15: official BAG Priminfo FAQ (plain-language cost sharing, DE/FR/IT) and franchise factors
    {
        "id": "priminfo-faq-kostenbeteiligung",
        "url": "https://www.priminfo.admin.ch/de/faq",
        "lang": "de",
        "topic": "BAG FAQ Kostenbeteiligung: Behandlungsdatum, Jahreswechsel (Frage 6)",
        "curated": True,
    },
    {
        "id": "priminfo-fr-faq-participation-couts",
        "url": "https://www.priminfo.admin.ch/fr/faq",
        "lang": "fr",
        "topic": "OFSP FAQ participation aux coûts (Frage 6)",
        "curated": True,
    },
    {
        "id": "priminfo-it-faq-partecipazione-costi",
        "url": "https://www.priminfo.admin.ch/it/faq",
        "lang": "it",
        "topic": "UFSP FAQ partecipazione ai costi (Frage 6)",
        "curated": True,
    },
    {
        "id": "priminfo-franchise-faktoren",
        "url": "https://www.priminfo.admin.ch/de/sparen/grundversicherung",
        "lang": "de",
        "topic": "BAG Franchise wählen: neutrale Faktoren (Frage 7)",
        "curated": True,
    },
    {
        "id": "priminfo-fr-franchise-facteurs",
        "url": "https://www.priminfo.admin.ch/fr/sparen/grundversicherung",
        "lang": "fr",
        "topic": "OFSP choisir sa franchise: facteurs (Frage 7)",
        "curated": True,
    },
    {
        "id": "priminfo-it-franchigia-fattori",
        "url": "https://www.priminfo.admin.ch/it/sparen/grundversicherung",
        "lang": "it",
        "topic": "UFSP scegliere la franchigia: fattori (Frage 7)",
        "curated": True,
    },
    {
        "id": "css-fr-contact",
        "url": "https://www.css.ch/fr/clients-prives/vite-regle/contact.html",
        "lang": "fr",
        "topic": "CSS contact et conseil médical (Frage 10)",
        "curated": True,
    },
    {
        "id": "css-it-contatto",
        "url": "https://www.css.ch/it/clienti-privati/presto-fatto/contatto.html",
        "lang": "it",
        "topic": "CSS contatto e consulenza medica (Frage 10)",
        "curated": True,
    },
    # CSS-179: manual pages that were in neither list, so a build only kept them by chance (index.json reload)
    {
        "id": "css-multimed-kostenbeteiligung",
        "url": "https://www.css.ch/content/dam/css/de/documents/privatkunden/richtig-versichert/571_d_multimed_berechnung_kostenbeteiligung.pdf",
        "lang": "de",
        "topic": "Modellspezifische Selbstbehalt-Limiten für Multimed",
        "curated": True,
    },
    # Made from the two synthetic challenge PDFs in data/: the url is their repo path (no web page exists),
    # so sources.cite gives no link for them. tests/test_knowledge_checksums.py checks that the paths exist.
    {
        "id": "challenge-sample-bills",
        "url": "data/synthetic_leistungsabrechnung.pdf, data/synthetic_leistungsabrechnung_v2.pdf",
        "lang": "de",
        "topic": "Musterabrechnungen für das Minimum-Szenario",
        "curated": True,
    },
    {
        "id": "challenge-upload-amounts",
        "url": "data/synthetic_leistungsabrechnung.pdf, data/synthetic_leistungsabrechnung_v2.pdf",
        "lang": "de",
        "topic": "Beträge der zwei synthetischen Upload-Muster",
        "curated": True,
    },
    # CSS-28: emergency number 144, when to call it (guardrail G2)
    {
        "id": "notfall-144",
        "url": "https://www.ch.ch/de/sicherheit-und-recht/gefahren-und-notfalle/",
        "lang": "de",
        "topic": "Notfall: Sanitätsnotruf 144, wann anrufen (G2)",
        "curated": True,
    },
    {
        "id": "notfall-fr-144",
        "url": "https://www.ch.ch/fr/securite-et-droit/dangers-et-urgences/",
        "lang": "fr",
        "topic": "Urgence : ambulance 144, quand appeler (G2)",
        "curated": True,
    },
    {
        "id": "notfall-it-144",
        "url": "https://www.ch.ch/it/sicurezza-e-diritto/pericoli-in-svizzera/",
        "lang": "it",
        "topic": "Emergenza: ambulanza 144 (G2)",
        "curated": True,
    },
]


# Inline HTML that trafilatura leaves in the Markdown ("1<sup>er</sup> janvier", "Art. 64<sup>bis</sup>", CSS-179).
# Only a short suffix of letters loses its tags and joins the word before it. Anything else, such as a
# footnote number ("CHF 300<sup>1</sup>"), keeps its tags: joined it would read as "CHF 3001", a wrong
# amount. tests/test_knowledge_checksums.py then fails on the raw tag, so a person decides.
_INLINE_SUFFIX = re.compile(r"<(sup|sub)>([^\W\d_]{1,6})</\1>", re.IGNORECASE)


def clean_text(text: str) -> str:
    """Same text on every OS and without inline suffix tags; this is the text that is hashed and written."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")  # same hash on every OS
    return _INLINE_SUFFIX.sub(r"\2", text)


def text_hash(text: str) -> str:
    """The `sha256` of a scraped page: the first 16 hex digits of the hash of its extracted text."""
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def read_page(path: Path) -> tuple[dict[str, str], str]:
    """(front matter, text) of a file in src/knowledge/; the text is what `render` was given.

    The inverse of `render`: without the blank line after the front matter, without the `# {title}`
    heading `render` adds when the text has no heading of its own, and without the final newline.
    A body that starts with `# {title}` is ambiguous: most BAG pages bring that heading themselves
    (trafilatura keeps the page's <h1>), a PDF gets it from `render`. The recorded sha256 says which.
    """
    raw = path.read_text(encoding="utf-8")
    head, _, body = raw.removeprefix("---\n").partition("\n---\n")
    fields = {k: json.loads(v) for k, _, v in (line.partition(": ") for line in head.splitlines())}
    text = body.removeprefix("\n").removesuffix("\n")
    heading = f"# {fields.get('title', '')}\n\n"
    if (text.startswith(heading) and not text[len(heading):].startswith("# ")
            and fields.get("sha256") != text_hash(text)):
        text = text[len(heading):]
    return fields, text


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
    title = (
        reader.metadata.title if reader.metadata and reader.metadata.title else ""
    ).strip()
    return title, "\n\n".join(p for p in pages if p)


def front_matter(fields: dict[str, str]) -> str:
    lines = ["---"]
    for key, value in fields.items():
        lines.append(f"{key}: {json.dumps(value, ensure_ascii=False)}")
    lines.append("---")
    return "\n".join(lines)


def extract(
    source: dict[str, str], client: httpx.Client, today: str
) -> tuple[dict[str, str], str]:
    """Fetch and extract one source without writing anything. Returns (front matter, text)."""
    response = client.get(source["url"])
    response.raise_for_status()
    is_pdf = "pdf" in response.headers.get("content-type", "") or source[
        "url"
    ].endswith(".pdf")
    title, text = (
        extract_pdf(response.content)
        if is_pdf
        else extract_html(response.text, source["url"])
    )
    text = clean_text(text)
    if len(text) < 200:
        raise ValueError(
            f"only {len(text)} characters extracted: check the page by hand"
        )

    phrase = find_recommendation(text)
    if phrase:
        raise ValueError(
            f"contains a deductible recommendation ({phrase!r}): curate the page by hand "
            "(CURATED) instead of scraping it"
        )

    entry = {
        "id": source["id"],
        "title": title or source["id"],
        "url": source["url"],
        "lang": source["lang"],
        "topic": source["topic"],
        "retrieved_at": today,
        "format": "pdf" if is_pdf else "html",
        "sha256": text_hash(text),
    }
    return entry, text


def find_recommendation(text: str) -> str | None:
    """Return the first forbidden deductible-recommendation phrase found in text, if any."""
    for phrase in FORBIDDEN_PHRASES:
        if re.search(phrase, text, flags=re.IGNORECASE):
            return phrase
    return None


class RobotsGate:
    """Reads /robots.txt once per host; a missing robots.txt (404) allows everything."""

    def __init__(self, http: httpx.Client) -> None:
        self.http = http
        self.parsers: dict[str, urllib.robotparser.RobotFileParser] = {}

    def allows(self, url: str) -> bool:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self.parsers:
            parser = urllib.robotparser.RobotFileParser()
            response = self.http.get(f"{origin}/robots.txt")
            if response.status_code in (404, 410):
                parser.parse([])
            else:
                response.raise_for_status()  # robots.txt unreadable: do not scrape blind
                parser.parse(response.text.splitlines())
            self.parsers[origin] = parser
        return self.parsers[origin].can_fetch(USER_AGENT, url)


def render(entry: dict[str, str], text: str) -> str:
    heading = "" if text.startswith("# ") else f"# {entry['title']}\n\n"
    return f"{front_matter(entry)}\n\n{heading}{text}\n"


def client() -> httpx.Client:
    return httpx.Client(
        headers={
            "User-Agent": USER_AGENT,
            "Accept-Language": "de-CH,de;q=0.9,fr;q=0.8,en;q=0.7",
        },
        timeout=30,
        follow_redirects=True,
    )


def build(
    source: dict[str, str], http: httpx.Client, today: str, strict: bool = False, force: bool = False
) -> dict[str, str]:
    path = OUT_DIR / f"{source['id']}.md"
    try:
        previous, old_text = read_page(path) if path.exists() else ({}, "")
    except ValueError as error:  # broken front matter, e.g. merge conflict markers
        if not force:
            raise ValueError(f"front matter unreadable ({error}): fix it, or overwrite with --only <id> --force") from error
        previous, old_text = {}, ""
    # CSS-179: a page edited by hand after the last build is not overwritten unseen. Its text no longer
    # matches its sha256, or it was already turned into a hand-made page but is still in knowledge_urls.txt.
    if not force and previous.get("sha256") and text_hash(old_text) != previous["sha256"]:
        raise ValueError(
            "edited by hand since the last build (its text no longer matches its sha256): keep the edit "
            "by moving the page to CURATED (format manual, with a note), or drop it with --only <id> --force"
        )
    if not force and previous and previous.get("format") not in ("html", "pdf"):
        raise ValueError(
            f"the page is format {previous.get('format')!r} (made by hand), not a scraped page: move its id from "
            "knowledge_urls.txt to CURATED, or drop the hand-made page with --only <id> --force"
        )
    entry, text = extract(source, http, today)
    if entry["title"] == source["id"] and previous.get("title"):
        entry["title"] = previous["title"]  # a PDF without a title keeps the one given by hand (CSS-179)
    elif previous.get("title") and entry["title"] != previous["title"]:
        # The guard above only covers the text; a title given by hand is replaced by the page's own title.
        print(f"WARN  {source['id']}: title changes from {previous['title']!r} to {entry['title']!r}", file=sys.stderr)
    findings = scan(text, source["id"])
    for finding in findings:
        print(f"WARN  {finding}", file=sys.stderr)
    if findings and strict:
        raise ValueError(f"{len(findings)} instruction-like passage(s), not written (--strict, CSS-118)")
    path.write_text(render(entry, text), encoding="utf-8", newline="\n")
    entry["file"] = path.name
    entry["chars"] = str(len(text))
    return entry


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", help="build only the source with this id")
    parser.add_argument(
        "--new", action="store_true", help="only sources that have no file yet"
    )
    parser.add_argument(
        "--strict", action="store_true",
        help="do not write a page with instruction-like text and exit with 1 (CSS-118)",
    )
    parser.add_argument(
        "--force", action="store_true",
        help="overwrite a scraped page even if it was edited by hand since the last build (CSS-179)",
    )
    args = parser.parse_args()

    curated_ids = {c["id"] for c in CURATED}
    listed = load_url_list()
    clash = [s["id"] for s in listed if s["id"] in curated_ids]
    if clash:
        print(
            f"{URLS_FILE.name}: {clash} are curated by hand; remove them from the list",
            file=sys.stderr,
        )
        return 2
    all_sources = listed + [{**c, "curated": True} for c in CURATED]
    sources = [s for s in all_sources if not args.only or s["id"] == args.only]
    if args.new:
        sources = [
            s
            for s in sources
            if not s.get("curated") and not (OUT_DIR / f"{s['id']}.md").exists()
        ]
    if not sources:
        print(f"no source with id {args.only!r}", file=sys.stderr)
        return 2

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    today = date.today().isoformat()
    index_path = OUT_DIR / "index.json"
    index = (
        {e["id"]: e for e in json.loads(index_path.read_text(encoding="utf-8"))}
        if index_path.exists()
        else {}
    )

    failed = []
    for source in [s for s in sources if s.get("curated")]:
        path = OUT_DIR / f"{source['id']}.md"
        if path.exists():
            head = (
                path.read_text(encoding="utf-8")
                .split("\n---\n", 1)[0]
                .removeprefix("---\n")
            )
            entry = {
                k: json.loads(v)
                for k, _, v in (line.partition(": ") for line in head.splitlines())
            }
            entry["file"] = path.name
            index[source["id"]] = entry
            print(f"kept  {source['id']:<34} curated by hand")
        else:
            failed.append(source["id"])
            print(f"MISS  {source['id']:<34} curated file missing", file=sys.stderr)
    sources = [s for s in sources if not s.get("curated")]

    with client() as http:
        robots = RobotsGate(http)
        for number, source in enumerate(sources):
            try:
                if number:
                    time.sleep(REQUEST_DELAY_SECONDS)
                if not robots.allows(source["url"]):
                    raise PermissionError("disallowed by robots.txt")
                entry = build(source, http, today, args.strict, args.force)
                index[entry["id"]] = entry
                print(f"ok    {entry['id']:<34} {entry['chars']:>7} chars")
            except Exception as error:  # report every failure, keep going
                failed.append(source["id"])
                print(f"FAIL  {source['id']:<34} {error}", file=sys.stderr)

    # Explicit UTF-8 and LF: on Windows the default would be cp1252 and CRLF (CSS-49).
    index_path.write_text(
        json.dumps(list(index.values()), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"\n{len(index)} sources in {OUT_DIR}/, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
