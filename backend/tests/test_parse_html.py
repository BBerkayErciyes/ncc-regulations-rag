from pathlib import Path

import pytest

from app.ingest.documents import ParseError
from app.ingest.parse_html import clean, parse_html

REGULATION = (Path(__file__).parent / "fixtures" / "regulation.html").read_bytes()


def test_only_the_article_body_is_kept_as_clean_lines():
    assert parse_html(REGULATION).lines == [
        "Example Campus Study Regulation",
        "PART I",
        "Aim and Terms",
        "Aim",
        "ARTICLE 1 – (1) This text sets the rules for tests.",
        "Terms",
        "ARTICLE 2",
        "(1) In this text:",
        "a) Campus: the example campus,",
        "b) Term: a semester.",
        "(2) Article 1 also applies to guests.",
        "PART II",
        "Grades",
        "Letter grades",
        "ARTICLE 3- (1) Grades are listed below.",
        "Grade | Points",
        "AA | 4.00",
        "a) First note",
        "b) Second note",
    ]


@pytest.mark.parametrize(
    "html",
    [
        b"<html><body><p>Not found</p></body></html>",
        b"<article><div class='field-name-body'><div class='field-item'> </div></div></article>",
    ],
)
def test_page_without_body_text_is_an_error(html):
    with pytest.raises(ParseError):
        parse_html(html)


def test_words_broken_by_the_site_are_repaired():
    broken = "sel ected fr om the list\u00a0wh ere\n needed"
    assert clean(broken) == "selected from the list where needed"
    assert clean("The room of the user") == "The room of the user"
