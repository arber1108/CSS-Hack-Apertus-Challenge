"""Split knowledge pages into small pieces (one section each) that keep their source data."""

from __future__ import annotations

import re
from dataclasses import dataclass

from src.knowledge_base import Source

MAX_CHARS = 1500  # longer sections are split at paragraph borders
MIN_CHARS = 60  # shorter pieces are glued to the previous piece of the same page


@dataclass(frozen=True)
class Chunk:
    chunk_id: str  # "<source id>#<n>"
    source_id: str
    title: str  # title of the source page
    lang: str
    url: str
    heading: str  # section heading ("" for text before the first heading)
    text: str

    def search_text(self) -> str:
        """Text that is indexed: page title and heading give context to short sections."""
        return "\n".join(p for p in (self.title, self.heading, self.text) if p)


_HEADING = re.compile(r"^(#{2,3})\s+(.*)$", re.MULTILINE)


def _split_long(text: str, max_chars: int) -> list[str]:
    parts, current = [], ""
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para:
            continue
        while len(para) > max_chars:  # one huge paragraph: cut at a sentence end if possible
            cut = para.rfind(". ", 0, max_chars)
            cut = cut + 1 if cut > max_chars // 2 else max_chars
            parts.append(para[:cut].strip())
            para = para[cut:].strip()
        if current and len(current) + len(para) + 2 > max_chars:
            parts.append(current)
            current = para
        else:
            current = f"{current}\n\n{para}" if current else para
    if current:
        parts.append(current)
    return parts


def chunk_source(source: Source, max_chars: int = MAX_CHARS) -> list[Chunk]:
    body = re.sub(r"^# .*\n", "", source.text, count=1).strip()  # page title is already in `title`
    sections: list[tuple[str, str]] = []
    matches = list(_HEADING.finditer(body))
    if not matches:
        sections.append(("", body))
    else:
        if body[: matches[0].start()].strip():
            sections.append(("", body[: matches[0].start()]))
        for i, m in enumerate(matches):
            end = matches[i + 1].start() if i + 1 < len(matches) else len(body)
            sections.append((m.group(2).strip(), body[m.end() : end]))

    pieces: list[tuple[str, str]] = []
    for heading, text in sections:
        for part in _split_long(text.strip(), max_chars):
            if pieces and len(part) < MIN_CHARS:
                prev_heading, prev_text = pieces[-1]
                pieces[-1] = (prev_heading, f"{prev_text}\n\n{heading + chr(10) if heading else ''}{part}")
            else:
                pieces.append((heading, part))

    return [
        Chunk(f"{source.id}#{n}", source.id, source.title, source.lang, source.url, heading, text)
        for n, (heading, text) in enumerate(pieces)
        if text.strip()
    ]


def chunk_sources(sources: list[Source], max_chars: int = MAX_CHARS) -> list[Chunk]:
    return [c for s in sources for c in chunk_source(s, max_chars)]
