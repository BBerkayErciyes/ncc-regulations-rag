"""Extract text lines from a PDF's text layer."""

import io
import re
from collections import Counter

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from app.ingest.documents import ParsedDocument, ParseError
from app.ingest.parse_html import clean

MIN_CHARS_PER_PAGE = 50
_PAGE_NUMBER = re.compile(r"^(page\s+|sayfa\s+)?\d{1,3}(\s*(/|of)\s*\d{1,3})?$", re.IGNORECASE)


def parse_pdf(data: bytes) -> ParsedDocument:
    try:
        pages = [page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages]
    except (PyPdfError, ValueError, KeyError) as exc:
        raise ParseError(f"unreadable PDF: {exc}") from exc

    page_lines = [[line for raw in page.splitlines() if (line := clean(raw))] for page in pages]
    if not any(page_lines):
        raise ParseError("PDF has no text layer (scanned?)")

    warnings = []
    thin = [
        str(number)
        for number, lines in enumerate(page_lines, start=1)
        if sum(map(len, lines)) < MIN_CHARS_PER_PAGE
    ]
    if thin:
        warnings.append(f"almost no text on PDF page(s) {', '.join(thin)}")
    return ParsedDocument("pdf", drop_page_furniture(page_lines), warnings)


def drop_page_furniture(pages: list[list[str]]) -> list[str]:
    """Remove page numbers, and headers or footers repeated on most pages."""
    edges = Counter(line for lines in pages for line in {*lines[:2], *lines[-2:]})
    repeated = {line for line, count in edges.items() if len(pages) >= 3 and count > len(pages) / 2}
    return [
        line
        for lines in pages
        for index, line in enumerate(lines)
        if not (
            (index < 2 or index >= len(lines) - 2)
            and (line in repeated or _PAGE_NUMBER.match(line))
        )
    ]
