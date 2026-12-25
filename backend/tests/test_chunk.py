from pathlib import Path

import pytest

from app.ingest.chunk import MAX_CHARS, chunk_document, numbering_warnings
from app.ingest.parse_html import parse_html

REGULATION = (Path(__file__).parent / "fixtures" / "regulation.html").read_bytes()


def words(count: int) -> str:
    return " ".join(["word"] * count) + "."


def test_one_chunk_per_article_with_part_and_title():
    chunks = chunk_document(parse_html(REGULATION).lines)

    assert [(c.article_number, c.article_title, c.part) for c in chunks] == [
        (None, None, None),
        ("1", "Aim", "PART I: Aim and Terms"),
        ("2", "Terms", "PART I: Aim and Terms"),
        ("3", "Letter grades", "PART II: Grades"),
    ]
    assert [c.ordinal for c in chunks] == [0, 1, 2, 3]
    assert chunks[1].content == "(1) This text sets the rules for tests."
    # A sentence that starts with "Article 1" is not a heading.
    assert chunks[2].content.endswith("(2) Article 1 also applies to guests.")
    assert "AA | 4.00" in chunks[3].content


@pytest.mark.parametrize(
    ("line", "number"),
    [
        ("ARTICLE 5 – (1) Text", "5"),
        ("Article 5- Text", "5"),
        ("ARTICLE 5 (1) Text", "5"),
        ("ARTICLE 5", "5"),
        ("MADDE 5 – (1) Metin", "5"),
        ("TRANSITORY ARTICLE 1– (1) Text", "Transitory 1"),
        ("Article 5 of the Law applies.", None),
        ("Articles 5 and 6 apply.", None),
    ],
)
def test_article_headings(line, number):
    assert chunk_document([line, "More text."])[-1].article_number == number


def test_line_between_bare_part_and_article_is_the_article_title():
    chunk = chunk_document(["PART I", "Aim", "ARTICLE 1 – (1) Text."])[0]
    assert (chunk.part, chunk.article_title) == ("PART I", "Aim")


def test_document_without_articles_is_split_at_headings():
    chunks = chunk_document(["Intro.", "Practical Courses:", "No exams.", "Extra Time:", "x"])
    assert [(c.article_number, c.article_title, c.content) for c in chunks] == [
        (None, None, "Intro."),
        (None, "Practical Courses", "No exams."),
        (None, "Extra Time", "x"),
    ]


def test_long_article_is_split_between_clauses_and_keeps_its_number():
    clauses = [f"({n}) {words(150)}" for n in range(1, 6)]
    chunks = chunk_document(["Exams", "ARTICLE 7", *clauses])

    assert [c.clauses for c in chunks] == ["1-2", "3-4", "5"]
    assert {(c.article_number, c.article_title) for c in chunks} == {("7", "Exams")}
    assert "\n".join(c.content for c in chunks) == "\n".join(clauses)


def test_clause_label_covers_restarted_numbering():
    lines = [
        "ARTICLE 9",
        f"(1) {words(100)}",
        f"(2) {words(100)}",
        "(1) Again.",
        f"(2) {words(200)}",
    ]
    assert [c.clauses for c in chunk_document(lines)] == ["1-2", "2"]


def test_long_clause_is_split_between_sub_items_then_sentences():
    items = [f"{letter}) {words(150)}" for letter in "abcd"]
    long_sentences = "(2) " + " ".join([words(50)] * 12)
    chunks = chunk_document(["ARTICLE 8", "(1) One of these holds:", *items, long_sentences])

    assert all(len(c.content) <= MAX_CHARS for c in chunks)
    assert {c.article_number for c in chunks} == {"8"}
    assert [c.clauses for c in chunks] == ["1", "1", "2", "2"]
    # The introduction is repeated, so sub-items do not lose their meaning.
    assert chunks[1].content.startswith("(1) One of these holds:\nc) ")
    assert chunks[2].content + " " + chunks[3].content == long_sentences


def test_numbering_warnings():
    def warnings(*numbers):
        return numbering_warnings([f"ARTICLE {n} - Text." for n in numbers])

    assert warnings(1, 2, 3) == []
    assert warnings(1, 2, 2, 5) == ["repeated article numbers: 2", "missing article numbers: 3, 4"]
    assert numbering_warnings(["Just text."]) == ["no article numbers found"]
    assert numbering_warnings(["ARTICLE 1 – (1) a", "(2) b", "(1) c"]) == [
        "clauses of article 1 are not in sequence: 1, 2, 1"
    ]


def test_only_a_block_of_bare_titles_is_title_only():
    def first(*preamble):
        return chunk_document([*preamble, "ARTICLE 1 – (1) Text."])[0]

    assert first("Example Directive", "In case of discrepancy, Turkish applies").title_only
    assert not first("Example Directive", "This directive regulates exchanges.").title_only
    assert not first("PART I").title_only
