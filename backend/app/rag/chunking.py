"""Structure-aware chunking.

Pages are split into paragraphs; paragraphs are packed into chunks of up to
`max_chars`. A numbered heading line ("3.2 Escalation timelines") starts a new
chunk and becomes the `section` of the chunks that follow it, which is what
citations display. Chunks never cross a page boundary, so every chunk has an
exact page number.
"""

import re
from dataclasses import dataclass

from app.rag.extraction import Page

HEADING = re.compile(r"^(\d+(?:\.\d+)*)\.?\s+([A-Z][^\n]{2,120})$")


@dataclass
class Chunk:
    index: int
    page_number: int
    section: str | None
    text: str


def _split_long(paragraph: str, max_chars: int) -> list[str]:
    if len(paragraph) <= max_chars:
        return [paragraph]
    sentences = re.split(r"(?<=[.!?;])\s+", paragraph)
    parts, cur = [], ""
    for s in sentences:
        while len(s) > max_chars:  # pathological sentence: hard split
            parts.append(s[:max_chars])
            s = s[max_chars:]
        if cur and len(cur) + len(s) + 1 > max_chars:
            parts.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        parts.append(cur)
    return parts


def chunk_pages(pages: list[Page], max_chars: int = 900, min_chars: int = 40) -> list[Chunk]:
    chunks: list[Chunk] = []
    section: str | None = None

    def flush(buf: list[str], page_no: int) -> None:
        # Never drop text: a fragment shorter than min_chars is merged into the
        # previous chunk when that chunk is on the same page and has room.
        text = "\n".join(buf).strip()
        if not text:
            return
        prev = chunks[-1] if chunks else None
        if (len(text) < min_chars and prev is not None and prev.page_number == page_no
                and len(prev.text) + len(text) + 1 <= max_chars):
            prev.text = f"{prev.text}\n{text}"
            return
        chunks.append(Chunk(len(chunks), page_no, section, text))

    for page in pages:
        buf: list[str] = []
        size = 0
        for para in [p.strip() for p in re.split(r"\n\s*\n|\n(?=\d+(?:\.\d+)*\.?\s+[A-Z])", page.text) if p.strip()]:
            first_line = para.split("\n", 1)[0].strip()
            m = HEADING.match(first_line)
            if m:
                if buf:
                    flush(buf, page.number)
                    buf, size = [], 0
                section = f"{m.group(1)} {m.group(2)}".strip()[:200]
            for piece in _split_long(para, max_chars):
                if buf and size + len(piece) + 1 > max_chars:
                    flush(buf, page.number)
                    buf, size = [], 0
                buf.append(piece)
                size += len(piece) + 1
        if buf:
            flush(buf, page.number)
    return chunks
