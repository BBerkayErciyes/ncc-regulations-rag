from pathlib import Path

import pytest

from app.ingest.discover import discover
from app.ingest.documents import ParseError

LIST_PAGE = (Path(__file__).parent / "fixtures" / "list_page.html").read_bytes()


def test_links_resolve_against_the_canonical_url_and_keep_their_category():
    documents = discover(LIST_PAGE, "https://ncc.example.edu/node/1")

    assert [(doc.url, doc.title, doc.category) for doc in documents] == [
        ("https://ncc.example.edu/ro/study-regulation", "Study Regulation", "Regulations"),
        ("https://ncc.example.edu/files/dorm.pdf", "Dorm Regulation", "Regulations"),
        ("https://ncc.example.edu/exam-directive", "Exam Directive", "Directives"),
    ]


def test_page_without_documents_is_an_error():
    html = b"<article><div class='field-name-body'><div class='field-item'>x</div></div></article>"
    with pytest.raises(ParseError):
        discover(html, "https://ncc.example.edu/node/1")
