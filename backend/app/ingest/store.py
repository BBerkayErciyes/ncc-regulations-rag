from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256

import psycopg
from pgvector import Vector

from app.ingest.documents import Chunk, ListedDocument, ParsedDocument


@dataclass(frozen=True)
class StoredState:
    content_hash: str
    pipeline_version: str


def get_state(conn: psycopg.Connection, url: str) -> StoredState | None:
    row = conn.execute(
        "SELECT content_hash, pipeline_version FROM documents WHERE source_url = %s", (url,)
    ).fetchone()
    return StoredState(*row) if row else None


def mark_unchanged(conn: psycopg.Connection, doc: ListedDocument, fetched_at: datetime) -> None:
    with conn.transaction():
        conn.execute(
            """
            UPDATE documents SET fetched_at = %s, category = %s, is_listed = true
            WHERE source_url = %s
            """,
            (fetched_at, doc.category, doc.url),
        )


def replace_document(
    conn: psycopg.Connection,
    doc: ListedDocument,
    parsed: ParsedDocument,
    language: str,
    content_hash: str,
    pipeline_version: str,
    warnings: list[str],
    fetched_at: datetime,
    chunks: list[Chunk],
    embeddings: list[list[float]],
) -> None:
    """Write the document and swap its chunks in one transaction."""
    with conn.transaction():
        row = conn.execute(
            """
            INSERT INTO documents (source_url, title, category, format, language, content_hash,
                                   pipeline_version, parse_warnings, fetched_at, updated_at)
            VALUES (%(url)s, %(title)s, %(category)s, %(format)s, %(language)s, %(hash)s,
                    %(version)s, %(warnings)s, %(fetched_at)s, %(fetched_at)s)
            ON CONFLICT (source_url) DO UPDATE SET
                title = EXCLUDED.title, category = EXCLUDED.category, format = EXCLUDED.format,
                language = EXCLUDED.language, content_hash = EXCLUDED.content_hash,
                pipeline_version = EXCLUDED.pipeline_version,
                parse_warnings = EXCLUDED.parse_warnings, is_listed = true,
                fetched_at = EXCLUDED.fetched_at, updated_at = EXCLUDED.updated_at
            RETURNING id
            """,
            {
                "url": doc.url,
                "title": doc.title,
                "category": doc.category,
                "format": parsed.format,
                "language": language,
                "hash": content_hash,
                "version": pipeline_version,
                "warnings": warnings,
                "fetched_at": fetched_at,
            },
        ).fetchone()
        document_id = row[0]
        conn.execute("DELETE FROM chunks WHERE document_id = %s", (document_id,))
        with conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO chunks (document_id, ordinal, part, article_number, article_title,
                                    clauses, language, content, content_hash, embedding,
                                    title_only)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                [
                    (
                        document_id,
                        chunk.ordinal,
                        chunk.part,
                        chunk.article_number,
                        chunk.article_title,
                        chunk.clauses,
                        language,
                        chunk.content,
                        sha256(chunk.content.encode()).hexdigest(),
                        Vector(vector),
                        chunk.title_only,
                    )
                    for chunk, vector in zip(chunks, embeddings, strict=True)
                ],
            )


def mark_unlisted(conn: psycopg.Connection, listed_urls: list[str]) -> list[str]:
    """Flag documents that are no longer on the list. They are kept, not deleted."""
    with conn.transaction():
        rows = conn.execute(
            """
            UPDATE documents SET is_listed = false
            WHERE is_listed AND source_url <> ALL(%s)
            RETURNING title
            """,
            (listed_urls,),
        ).fetchall()
    return [title for (title,) in rows]


def count_rows(conn: psycopg.Connection) -> tuple[int, int]:
    return conn.execute(
        "SELECT (SELECT count(*) FROM documents), (SELECT count(*) FROM chunks)"
    ).fetchone()
