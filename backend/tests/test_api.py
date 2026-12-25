from contextlib import nullcontext

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app.embed import EmbeddingError
from app.retrieval.search import Hit
from app.retrieval.service import SearchResult

HIT = Hit(
    7, "Dorm Rules", "https://x.example/dorms", None, "Extra Time", "PART I", None, "Text", 0.8
)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "connect", lambda: nullcontext("connection"))
    with TestClient(main.app) as test_client:
        yield test_client


def answer_with(client, function):
    client.app.state.retriever = type("Fake", (), {"search": staticmethod(function)})


def test_search_returns_citable_results(client):
    calls = []

    def search(conn, question, variant, limit):
        calls.append((question, variant, limit))
        return SearchResult([HIT], 0.8, "extra time")

    answer_with(client, search)
    body = client.get("/api/search", params={"q": "ek süre", "variant": "hybrid"}).json()

    assert calls == [("ek süre", main.VARIANTS["hybrid"], 5)]
    assert body["variant"] == "hybrid"
    assert body["results"] == [
        {
            "document": "Dorm Rules",
            "source_url": "https://x.example/dorms",
            "article": None,
            "heading": "Extra Time",
            "part": "PART I",
            "clauses": None,
            "content": "Text",
            "score": 0.8,
        }
    ]


def test_weak_best_match_is_marked_as_not_relevant(client):
    answer_with(client, lambda *args: SearchResult([HIT], -1.0, "x"))
    assert client.get("/api/search", params={"q": "wifi"}).json()["relevant"] is False


@pytest.mark.parametrize("params", [{}, {"q": "x"}, {"q": "ok", "variant": "magic"}])
def test_invalid_requests(client, params):
    assert client.get("/api/search", params=params).status_code == 422


def test_unavailable_model_is_503(client):
    def fail(*args):
        raise EmbeddingError("down")

    answer_with(client, fail)
    assert client.get("/api/search", params={"q": "yurt"}).status_code == 503
