"""Load the knowledge base into one context block for Apertus.

Every source keeps its ID, title and URL, so every answer can cite the URL of the source it used.
By default the answer step passes only the top search pieces (src/retrieval/, arc42 AD11); this
module builds the full context used when retrieval is off or finds nothing.

    from knowledge_base import load_sources, build_context
    context = build_context(load_sources())
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

KNOWLEDGE_DIR = Path(__file__).parent / "knowledge"


@dataclass(frozen=True)
class Source:
    id: str
    title: str
    url: str
    lang: str
    retrieved_at: str
    text: str


def _split_front_matter(raw: str) -> tuple[dict[str, str], str]:
    if not raw.startswith("---\n"):
        return {}, raw
    head, _, body = raw[4:].partition("\n---\n")
    meta = {}
    for line in head.splitlines():
        key, _, value = line.partition(": ")
        meta[key] = json.loads(value) if value.startswith('"') else value
    return meta, body.strip()


def load_sources(directory: Path = KNOWLEDGE_DIR) -> list[Source]:
    sources = []
    for path in sorted(directory.glob("*.md")):
        meta, body = _split_front_matter(path.read_text(encoding="utf-8"))
        sources.append(
            Source(
                id=meta.get("id", path.stem),
                title=meta.get("title", path.stem),
                url=meta.get("url", ""),
                lang=meta.get("lang", ""),
                retrieved_at=meta.get("retrieved_at", ""),
                text=body,
            )
        )
    return sources


def build_context(sources: list[Source]) -> str:
    """One block per source; the model is told to cite by id, and the app maps id -> url."""
    blocks = [
        f'<source id="{s.id}" title="{s.title}" url="{s.url}" retrieved="{s.retrieved_at}">\n{s.text}\n</source>'
        for s in sources
    ]
    return "\n\n".join(blocks)


if __name__ == "__main__":
    loaded = load_sources()
    context = build_context(loaded)
    print(f"{len(loaded)} sources, {len(context):,} characters (~{len(context) // 4:,} tokens)")
    for s in loaded:
        print(f"  {s.id:<34} {len(s.text):>7} chars  {s.url}")
