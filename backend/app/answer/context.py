"""Turns retrieved chunks into the whole articles they belong to."""

from dataclasses import dataclass
from itertools import groupby

import psycopg

from app.retrieval.search import Hit


@dataclass(frozen=True)
class Article:
    id: str  # label for one request, such as "A1"
    document_title: str
    source_url: str
    number: str | None
    title: str | None
    part: str | None
    content: str

    @property
    def text(self) -> str:
        """The content for a reader.

        When a long clause is split, every chunk repeats its first line ("(2) Students are
        dismissed if:"). That helps search and the model, but is not in the source.
        """
        lines: list[str] = []
        for line in self.content.split("\n"):
            if not (line.endswith(":") and line in lines):
                lines.append(line)
        return "\n".join(lines)


def expand_to_articles(conn: psycopg.Connection, hits: list[Hit]) -> list[Article]:
    """The articles of the hits, best hit first, each with all of its chunks in document order.

    An article is a run of neighbouring chunks with the same number, title and part. For text
    without an article number that run is its own section. Requiring neighbours keeps apart
    sections that share a heading, and numbers that restart in an appendix.
    """
    rows = conn.execute(
        """
        SELECT c.id, d.title, d.source_url, c.article_number, c.article_title, c.part, c.content
        FROM chunks c JOIN documents d ON d.id = c.document_id
        WHERE NOT c.title_only
          AND c.document_id IN (SELECT document_id FROM chunks WHERE id = ANY(%s))
        ORDER BY c.document_id, c.ordinal
        """,
        ([hit.chunk_id for hit in hits],),
    ).fetchall()

    run_of_chunk = {}
    for place, group in groupby(rows, key=lambda row: row[1:6]):
        chunks = list(group)
        run = (place, "\n".join(chunk[6] for chunk in chunks), chunks[0][0])
        run_of_chunk |= {chunk[0]: run for chunk in chunks}

    # A chunk can be gone if its document was ingested again since the search.
    runs = dict.fromkeys(run_of_chunk[h.chunk_id] for h in hits if h.chunk_id in run_of_chunk)
    return [
        Article(f"A{index}", *place, content)
        for index, (place, content, _) in enumerate(runs, start=1)
    ]
