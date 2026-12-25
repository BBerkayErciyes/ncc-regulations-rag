from contextlib import nullcontext

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app.answer.context import Article
from app.answer.service import AnswerResult
from app.embed import EmbeddingError
from app.ratelimit import RateLimiter
from app.retrieval.search import Hit
from app.retrieval.service import SearchResult

URL = "https://x.example/dorms"
HIT = Hit(7, "Dorm Rules", URL, None, "Extra Time", "PART I", None, "Text", 0.8)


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
            "source_url": URL,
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


ARTICLE = Article("A1", "Dorm Rules", URL, "4", "Fees", "PART I", "Whole text")


def answers_with(client, function):
    client.app.state.answers = type("Fake", (), {"ask": staticmethod(function)})


def ask(client, question="Is there a fee?"):
    return client.post("/api/answer", json={"question": question})


def test_answer_with_citations(client):
    questions = []

    def reply(question):
        questions.append(question)
        return AnswerResult("answered", "Binding.", 0.7, "Yes.", [ARTICLE], [ARTICLE], ["In May."])

    answers_with(client, reply)
    assert ask(client, "  Is there a fee? ").json() == {
        "status": "answered",
        "answer": "Yes.",
        "conditions": ["In May."],
        "citations": [
            {
                "document": "Dorm Rules",
                "article": "4",
                "title": "Fees",
                "source_url": URL,
                "content": "Whole text",
            }
        ],
        "retrieved_articles": [],
        "disclaimer": "Binding.",
    }
    assert questions == ["Is there a fee?"]


def test_refusal_does_not_list_articles(client):
    answers_with(client, lambda q: AnswerResult("refused", "Binding.", 0.7, articles=[ARTICLE]))
    body = ask(client).json()
    assert body["status"] == "refused"
    assert (body["answer"], body["citations"], body["retrieved_articles"]) == (None, [], [])


def test_without_the_model_the_found_articles_are_returned(client):
    result = AnswerResult("llm_unavailable", "Binding.", 0.7, articles=[ARTICLE])
    answers_with(client, lambda q: result)
    response = ask(client)

    assert response.status_code == 200
    body = response.json()
    assert (body["status"], body["answer"], body["citations"]) == ("llm_unavailable", None, [])
    assert [article["content"] for article in body["retrieved_articles"]] == ["Whole text"]


@pytest.mark.parametrize("question", ["", "  x  ", "x" * 501])
def test_invalid_questions(client, question):
    assert ask(client, question).status_code == 422


def test_answer_needs_the_embedding_model(client):
    def fail(question):
        raise EmbeddingError("down")

    answers_with(client, fail)
    assert ask(client).status_code == 503


def test_answers_are_limited_per_client(client):
    answers_with(client, lambda q: AnswerResult("refused", "Binding.", 0.1))
    client.app.state.answer_limiter = RateLimiter(2)

    assert ask(client, "x").status_code == 422  # does not count
    assert [ask(client).status_code for _ in range(3)] == [200, 200, 429]
    assert 0 < int(ask(client).headers["Retry-After"]) <= 60


def test_article_text_does_not_repeat_the_line_that_every_chunk_starts_with():
    content = "(1) One.\n(2) Dismissed if:\na) late\n(2) Dismissed if:\nb) absent\nb) absent"
    article = Article("A1", "Dorm Rules", URL, "4", None, None, content)
    assert article.text == "(1) One.\n(2) Dismissed if:\na) late\nb) absent\nb) absent"
