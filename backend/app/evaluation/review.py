"""Write the question set as a Markdown checklist, with the text of the expected articles."""

import psycopg

from app.evaluation.questions import Question
from app.retrieval.service import Retriever, Variant

_HEADER = """# Evaluation questions to review

A label is only **verified** once a person has checked it; `ai-reviewed` ones are not.
For each question, check that:

1. a student would really ask it, and
2. the expected article answers it (or, for unanswerable ones, that no document does).

To accept one, change its `status` to `verified` in `eval/questions.json`. If the label is wrong,
correct `expected`. The closest articles come from vector search and are only a hint for spotting
missing labels.

This file contains text of the regulations. Do not commit it.
"""


def expected_chunks(conn: psycopg.Connection, question: Question) -> list[tuple[str, list]]:
    """The stored text behind each expected article. A missing article is an error."""
    found = []
    for expected in question.expected:
        rows = conn.execute(
            """
            SELECT d.title, d.source_url, c.article_number, c.article_title, c.content
            FROM chunks c JOIN documents d ON d.id = c.document_id
            WHERE d.source_url LIKE '%%/' || %s AND d.is_listed AND NOT c.title_only
            ORDER BY c.ordinal
            """,
            (expected.document,),
        ).fetchall()
        rows = [row for row in rows if expected.matches(row[1], row[2], row[3])]
        if not rows:
            raise ValueError(f"{question.id}: {expected} is not in the database")
        title, url, number, heading, _ = rows[0]
        place = f"Article {number}" + (f" ({heading})" if heading else "") if number else heading
        found.append((f"[{title}]({url}), {place}", [row[4] for row in rows]))
    return found


def review_markdown(
    conn: psycopg.Connection, retriever: Retriever, questions: list[Question]
) -> str:
    lines = [_HEADER]
    for question in questions:
        lines += [
            f"## {question.id}: {question.question}",
            "",
            f"- [ ] checked (status: {question.status}, split: {question.split})",
            f"- Note: {question.note}",
        ]
        if question.answerable:
            for place, contents in expected_chunks(conn, question):
                lines += [f"- Expected: {place}", ""]
                lines += [f"  > {line}" for content in contents for line in content.split("\n")]
                lines.append("")
        else:
            lines.append("- Expected: **no answer in the documents**")
        hits = retriever.search(conn, question.question, Variant(), 5).hits
        lines.append("- Closest articles:")
        for hit in hits:
            place = f"Article {hit.article_number}" if hit.article_number else "no number"
            lines.append(f"  - {hit.document_title}, {place}: {hit.heading or 'untitled'}")
        lines.append("")
    return "\n".join(lines)
