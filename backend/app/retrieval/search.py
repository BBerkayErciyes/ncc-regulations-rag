"""The two database searches and the rank fusion that joins them."""

from dataclasses import dataclass

import psycopg
from pgvector import Vector

RRF_K = 60


@dataclass(frozen=True)
class Hit:
    chunk_id: int
    document_title: str
    source_url: str
    article_number: str | None
    heading: str | None
    part: str | None
    clauses: str | None
    content: str
    score: float


_COLUMNS = """
    c.id, d.title, d.source_url, c.article_number, c.article_title, c.part, c.clauses, c.content
"""
_SEARCHABLE = "NOT c.title_only AND d.is_listed"


def dense_search(conn: psycopg.Connection, embedding: list[float], limit: int) -> list[Hit]:
    """Scores are cosine similarities."""
    rows = conn.execute(
        f"""
        SELECT {_COLUMNS}, 1 - (c.embedding <=> %(vector)s) AS score
        FROM chunks c JOIN documents d ON d.id = c.document_id
        WHERE {_SEARCHABLE}
        ORDER BY c.embedding <=> %(vector)s, c.id
        LIMIT %(limit)s
        """,
        {"vector": Vector(embedding), "limit": limit},
    ).fetchall()
    return [Hit(*row) for row in rows]


def full_text_search(conn: psycopg.Connection, question: str, limit: int) -> list[Hit]:
    """Rank chunks that share any word with the question.

    The words are joined with OR: a question rarely has all of its words in one article. They are
    stemmed as English, which is the language of every stored document.
    """
    rows = conn.execute(
        f"""
        WITH question AS (
            SELECT string_agg(quote_literal(lexeme), ' | ')::tsquery AS words
            FROM unnest(to_tsvector('english', %(question)s))
        )
        SELECT {_COLUMNS}, ts_rank(c.search_vector, q.words, 1) AS score
        FROM question q, chunks c JOIN documents d ON d.id = c.document_id
        WHERE {_SEARCHABLE} AND c.search_vector @@ q.words
        ORDER BY score DESC, c.id
        LIMIT %(limit)s
        """,
        {"question": question, "limit": limit},
    ).fetchall()
    return [Hit(*row) for row in rows]


def reciprocal_rank_fusion(rankings: list[list[int]]) -> list[tuple[int, float]]:
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1 / (RRF_K + rank)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))
