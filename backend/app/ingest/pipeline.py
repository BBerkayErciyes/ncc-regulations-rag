"""Fetch, parse, chunk, embed and store every listed document."""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from hashlib import sha256

import httpx
import psycopg

from app.ingest import store
from app.ingest.chunk import MAX_CHARS, chunk_document, numbering_warnings
from app.ingest.discover import discover
from app.ingest.documents import Chunk, ListedDocument, ParsedDocument, ParseError
from app.ingest.embed import EmbeddingError, OllamaEmbedder
from app.ingest.fetch import Fetcher, FetchError, Response
from app.ingest.language import detect_language
from app.ingest.parse_html import parse_html
from app.ingest.parse_pdf import parse_pdf

log = logging.getLogger(__name__)

# Bump when parsing or chunking changes, so that stored documents are rebuilt.
PARSER_VERSION = 1


@dataclass
class DocumentResult:
    title: str
    url: str
    status: str  # "stored", "unchanged", "parsed" (dry run) or "failed"
    chunks: list[Chunk] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    error: str | None = None


@dataclass
class IngestReport:
    results: list[DocumentResult] = field(default_factory=list)
    unlisted: list[str] = field(default_factory=list)

    @property
    def failed(self) -> list[DocumentResult]:
        return [result for result in self.results if result.status == "failed"]


def parse(response: Response) -> ParsedDocument:
    content_type = response.content_type.split(";")[0].strip().lower()
    if content_type == "application/pdf" or response.content.startswith(b"%PDF-"):
        return parse_pdf(response.content)
    if content_type in ("text/html", "application/xhtml+xml"):
        return parse_html(response.content)
    raise ParseError(f"unsupported content type: {content_type or 'unknown'}")


def embedding_text(title: str, chunk: Chunk) -> str:
    heading = " ".join(
        text
        for text in (
            f"Article {chunk.article_number}" if chunk.article_number else None,
            chunk.article_title,
        )
        if text
    )
    return "\n".join(text for text in (title, heading, chunk.content) if text)


def pipeline_version(model: str) -> str:
    return f"parser={PARSER_VERSION};max_chars={MAX_CHARS};model={model}"


def ingest(
    list_url: str,
    fetcher: Fetcher,
    conn: psycopg.Connection | None,
    embedder: OllamaEmbedder | None,
    on_result: Callable[[DocumentResult], None] = lambda result: None,
) -> IngestReport:
    """Without a connection and an embedder this is a dry run: parse and chunk only."""
    list_page = fetcher.get(list_url)
    documents = discover(list_page.content, list_page.url)
    report = IngestReport()
    for doc in documents:
        try:
            result = ingest_document(doc, fetcher, conn, embedder)
        except (FetchError, ParseError, EmbeddingError, httpx.HTTPError) as exc:
            result = DocumentResult(doc.title, doc.url, "failed", error=str(exc))
        report.results.append(result)
        on_result(result)
    if conn is not None:
        report.unlisted = store.mark_unlisted(conn, [doc.url for doc in documents])
    return report


def ingest_document(
    doc: ListedDocument,
    fetcher: Fetcher,
    conn: psycopg.Connection | None,
    embedder: OllamaEmbedder | None,
) -> DocumentResult:
    response = fetcher.get(doc.url)
    fetched_at = datetime.now(UTC)
    parsed = parse(response)
    chunks = chunk_document(parsed.lines)
    warnings = parsed.warnings + numbering_warnings(parsed.lines)
    if conn is None or embedder is None:
        return DocumentResult(doc.title, doc.url, "parsed", chunks, warnings)

    content_hash = sha256(f"{doc.title}\n{parsed.text}".encode()).hexdigest()
    version = pipeline_version(embedder.model)
    if store.get_state(conn, doc.url) == store.StoredState(content_hash, version):
        store.mark_unchanged(conn, doc, fetched_at)
        return DocumentResult(doc.title, doc.url, "unchanged", chunks, warnings)

    embeddings = embedder.embed([embedding_text(doc.title, chunk) for chunk in chunks])
    store.replace_document(
        conn,
        doc,
        parsed,
        language=detect_language(parsed.text),
        content_hash=content_hash,
        pipeline_version=version,
        warnings=warnings,
        fetched_at=fetched_at,
        chunks=chunks,
        embeddings=embeddings,
    )
    return DocumentResult(doc.title, doc.url, "stored", chunks, warnings)
