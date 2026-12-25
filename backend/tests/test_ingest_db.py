"""Runs the whole pipeline against a real database, with a fake site and a fake embedder."""

import json
import os
from pathlib import Path

import httpx
import pytest

from app.db import connect
from app.ingest.embed import DIMENSIONS, OllamaEmbedder
from app.ingest.fetch import Fetcher
from app.ingest.pipeline import ingest

DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
FIXTURES = Path(__file__).parent / "fixtures"
SITE = "https://ncc.example.edu"

pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="TEST_DATABASE_URL is not set")


@pytest.fixture
def conn():
    # Everything runs inside one transaction that is rolled back, so stored data is untouched.
    with connect(DATABASE_URL) as connection:
        connection.autocommit = False
        connection.execute("DELETE FROM documents")
        yield connection
        connection.rollback()


class FakeSite:
    def __init__(self):
        regulation = (FIXTURES / "regulation.html").read_bytes()
        self.pages = {
            "/node/1": (FIXTURES / "list_page.html").read_bytes(),
            "/ro/study-regulation": regulation,
            "/exam-directive": regulation.replace(b"Study Regulation", b"Exam Directive"),
        }
        self.embedded = 0

    def web(self, request):
        page = self.pages.get(request.url.path)
        if page is None:
            return httpx.Response(404)
        return httpx.Response(200, content=page, headers={"content-type": "text/html"})

    def ollama(self, request):
        texts = json.loads(request.content)["input"]
        self.embedded += len(texts)
        return httpx.Response(200, json={"embeddings": [[0.5] * DIMENSIONS for _ in texts]})

    def ingest(self, conn):
        self.embedded = 0
        with (
            Fetcher(
                "test",
                0,
                "ncc.example.edu",
                transport=httpx.MockTransport(self.web),
                sleep=lambda seconds: None,
            ) as fetcher,
            OllamaEmbedder("http://ollama", "m", httpx.MockTransport(self.ollama)) as embedder,
        ):
            report = ingest(f"{SITE}/node/1", fetcher, conn, embedder)
        return [result.status for result in report.results], report


def test_ingestion_is_idempotent(conn):
    site = FakeSite()
    # The dorm PDF does not exist on the fake site; it must not stop the others.
    assert site.ingest(conn)[0] == ["stored", "failed", "stored"]
    ids = conn.execute("SELECT id FROM chunks ORDER BY id").fetchall()
    assert len(ids) == 8

    # Changes outside the article body do not count.
    site.pages["/ro/study-regulation"] += b"<p>visitor 42</p>"
    assert site.ingest(conn)[0] == ["unchanged", "failed", "unchanged"]
    assert site.embedded == 0
    assert conn.execute("SELECT id FROM chunks ORDER BY id").fetchall() == ids


def test_changed_document_is_replaced_and_removed_one_is_flagged(conn):
    site = FakeSite()
    site.ingest(conn)
    page = site.pages["/ro/study-regulation"]
    site.pages["/ro/study-regulation"] = page.replace(b"guests", b"visitors")
    site.pages["/node/1"] = site.pages["/node/1"].replace(b"/exam-directive", b"/files/dorm.pdf")

    statuses, report = site.ingest(conn)

    assert statuses == ["stored", "failed"]
    assert site.embedded == 4
    assert report.unlisted == ["Exam Directive"]
    found = conn.execute(
        """
        SELECT c.article_number FROM chunks c JOIN documents d ON d.id = c.document_id
        WHERE d.is_listed AND c.search_vector @@ to_tsquery('english', 'visitor')
        """
    ).fetchall()
    assert found == [("2",)]
