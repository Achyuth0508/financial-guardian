"""Citation validation: a citation is accepted only if it names a source that
was actually retrieved for this answer AND its quoted text really appears in
that source. This catches invented sources and paraphrases presented as quotes."""

import re
from dataclasses import dataclass

from app.rag.retrieval import Passage

_WS = re.compile(r"\s+")


def normalize(s: str) -> str:
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("–", "-").replace("—", "-")
    return _WS.sub(" ", s).strip().lower().strip(" .\"'")


@dataclass
class CitationCheck:
    source_id: str
    quote: str
    valid: bool
    reason: str
    chunk_id: int | None = None
    document_id: int | None = None

    def as_dict(self) -> dict:
        return self.__dict__.copy()


def check(source_id: str, quote: str, sources: dict[str, Passage], min_quote_chars: int = 12) -> CitationCheck:
    p = sources.get(source_id)
    if p is None:
        return CitationCheck(source_id, quote, False, "unknown_source")
    q = normalize(quote)
    if len(q) < min_quote_chars:
        return CitationCheck(source_id, quote, False, "quote_too_short", p.chunk_id, p.document_id)
    if q not in normalize(p.text):
        return CitationCheck(source_id, quote, False, "quote_not_in_source", p.chunk_id, p.document_id)
    return CitationCheck(source_id, quote, True, "verified", p.chunk_id, p.document_id)
