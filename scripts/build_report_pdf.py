"""Render technical_report.md to RemontadAI_Report.pdf (A4, max. 6 pages without references).

    uv run --with markdown --with weasyprint python scripts/build_report_pdf.py

On macOS WeasyPrint needs Pango (`brew install pango`). Prints the page count and the page on which
the References section starts, so the 6-page limit can be checked.
"""

from pathlib import Path

import markdown
from weasyprint import HTML

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "technical_report.md"
OUT = ROOT / "RemontadAI_Report.pdf"
REPO = "https://github.com/arber1108/CSS-Hack-Apertus-Challenge/blob/main/"

CSS = """
@page { size: A4; margin: 15mm 15mm 16mm 15mm;
  @bottom-center { content: counter(page) " / " counter(pages); font-size: 8pt; color: #666; } }
body { font-family: Helvetica, Arial, sans-serif; font-size: 10pt; line-height: 1.38; color: #111; }
h1 { font-size: 15pt; margin: 0 0 4pt; }
h2 { font-size: 11pt; margin: 9pt 0 3pt; border-bottom: 0.5pt solid #999; padding-bottom: 1pt; }
p, ul, ol { margin: 2pt 0 4pt; }
ul, ol { padding-left: 14pt; }
li { margin: 0.5pt 0; }
table { border-collapse: collapse; width: 100%; margin: 3pt 0 5pt; font-size: 8.3pt; line-height: 1.25; }
th, td { border: 0.4pt solid #bbb; padding: 1.5pt 3pt; vertical-align: top; text-align: left; }
th { background: #eee; }
code { font-family: Menlo, Courier, monospace; font-size: 0.88em; }
pre { background: #f4f4f4; padding: 4pt; font-size: 7.6pt; line-height: 1.25; white-space: pre-wrap; }
a { color: #0b4f9c; text-decoration: none; }
h2#references { page-break-before: auto; }
"""


def main() -> None:
    text = SRC.read_text(encoding="utf-8")
    body = markdown.markdown(text, extensions=["tables", "fenced_code", "toc", "sane_lists"])
    # Relative repo links become GitHub links in the PDF.
    body = body.replace('href="docs/', f'href="{REPO}docs/').replace(
        'href="challenge_description.md', f'href="{REPO}challenge_description.md'
    )
    html = f"<html><head><meta charset='utf-8'><style>{CSS}</style></head><body>{body}</body></html>"
    doc = HTML(string=html, base_url=str(ROOT)).render()
    ref_page = None
    for i, page in enumerate(doc.pages, 1):
        for box in _walk(page._page_box):
            if getattr(box, "element_tag", None) == "h2" and box.element is not None and box.element.get("id") == "references":
                ref_page = ref_page or i
    doc.write_pdf(OUT)
    print(f"{OUT.name}: {len(doc.pages)} pages, References start on page {ref_page}")


def _walk(box):
    yield box
    for child in getattr(box, "children", []) or []:
        yield from _walk(child)


if __name__ == "__main__":
    main()
