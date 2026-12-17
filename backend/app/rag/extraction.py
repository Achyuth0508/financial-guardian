"""File validation and text extraction. All uploaded content is untrusted."""

import csv
import io
import re
from dataclasses import dataclass

from pypdf import PdfReader

ALLOWED = {
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".csv": "text/csv",
}
MAX_PDF_PAGES = 200
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class ExtractionError(ValueError):
    pass


@dataclass
class Page:
    number: int  # 1-based
    text: str


def detect_type(filename: str, head: bytes) -> tuple[str, str]:
    """Return (extension, mime) after checking the extension AND the file content agree."""
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    if ext not in ALLOWED:
        raise ExtractionError(f"Unsupported file type '{ext or 'none'}'. Allowed: PDF, TXT, MD, CSV.")
    if ext == ".pdf":
        if not head.startswith(b"%PDF-"):
            raise ExtractionError("File has a .pdf extension but is not a PDF.")
    else:
        try:
            head.decode("utf-8")
        except UnicodeDecodeError:
            # head may cut a multi-byte char; only reject if clearly binary
            if b"\x00" in head:
                raise ExtractionError("Text file contains binary data.") from None
    return ext, ALLOWED[ext]


def clean_text(text: str) -> str:
    text = _CONTROL.sub("", text).replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return "\n".join(line.strip() for line in text.split("\n")).strip()


def extract_pages(data: bytes, ext: str) -> list[Page]:
    if ext == ".pdf":
        try:
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise ExtractionError("Encrypted PDFs are not supported.")
            if len(reader.pages) > MAX_PDF_PAGES:
                raise ExtractionError(f"PDF has more than {MAX_PDF_PAGES} pages.")
            pages = [Page(i + 1, clean_text(p.extract_text() or "")) for i, p in enumerate(reader.pages)]
        except ExtractionError:
            raise
        except Exception as e:
            raise ExtractionError(f"Could not read PDF: {type(e).__name__}") from e
        if not any(p.text for p in pages):
            raise ExtractionError("PDF contains no extractable text (scanned images need OCR, which is not supported).")
        return pages
    text = data.decode("utf-8", errors="replace")
    if ext == ".csv":
        text = _csv_to_text(text)
    return [Page(1, clean_text(text))]


def _csv_to_text(text: str) -> str:
    """Render CSV rows as 'header: value' lines so each row is a readable, citable unit."""
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return ""
    header, out = rows[0], []
    for i, row in enumerate(rows[1:5001], start=1):
        out.append(f"Row {i}: " + "; ".join(f"{h}: {v}" for h, v in zip(header, row, strict=False) if v != ""))
    return "\n\n".join(out)
