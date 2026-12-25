from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from typing import Annotated, Literal

import psycopg
from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, StringConstraints

from app.answer.context import Article
from app.answer.service import AnswerResult, Status
from app.config import settings
from app.db import connect
from app.embed import EmbeddingError
from app.factory import build_answer_service, build_retriever
from app.retrieval.rerank import RerankerUnavailable
from app.retrieval.search import Hit
from app.retrieval.service import VARIANTS

VariantName = Literal[tuple(VARIANTS)]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    if settings.retrieval_variant not in VARIANTS:
        raise ValueError(f"unknown RETRIEVAL_VARIANT: {settings.retrieval_variant}")
    app.state.retriever = build_retriever()
    app.state.answers = build_answer_service(app.state.retriever)
    yield


app = FastAPI(title="METU NCC Regulations Assistant", lifespan=lifespan)


class SearchHit(BaseModel):
    document: str
    source_url: str
    article: str | None
    heading: str | None
    part: str | None
    clauses: str | None
    content: str
    score: float

    @classmethod
    def from_hit(cls, hit: Hit) -> "SearchHit":
        return cls(
            document=hit.document_title,
            source_url=hit.source_url,
            article=hit.article_number,
            heading=hit.heading,
            part=hit.part,
            clauses=hit.clauses,
            content=hit.content,
            score=hit.score,
        )


class SearchResponse(BaseModel):
    variant: str
    searched_text: str
    confidence: float
    # False when the best match is too weak to answer from.
    relevant: bool
    results: list[SearchHit]


class AnswerRequest(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=500)]


class Citation(BaseModel):
    document: str
    article: str | None
    title: str | None
    source_url: str

    @classmethod
    def from_article(cls, article: Article) -> "Citation":
        return cls(
            document=article.document_title,
            article=article.number,
            title=article.title,
            source_url=article.source_url,
        )


class RetrievedArticle(Citation):
    content: str


class AnswerResponse(BaseModel):
    status: Status
    answer: str | None
    citations: list[Citation]
    # What was found, for the reader to look through. Only filled when the status is
    # llm_unavailable; nothing has checked that these articles answer the question.
    retrieved_articles: list[RetrievedArticle]
    disclaimer: str

    @classmethod
    def from_result(cls, result: AnswerResult) -> "AnswerResponse":
        retrieved = result.articles if result.status == "llm_unavailable" else []
        return cls(
            status=result.status,
            answer=result.answer,
            citations=[Citation.from_article(article) for article in result.citations],
            retrieved_articles=[
                RetrievedArticle(
                    **Citation.from_article(article).model_dump(), content=article.content
                )
                for article in retrieved
            ],
            disclaimer=result.disclaimer,
        )


@contextmanager
def unavailable_as_503() -> Iterator[None]:
    try:
        yield
    except psycopg.OperationalError as exc:
        raise HTTPException(status_code=503, detail="database unavailable") from exc
    except EmbeddingError as exc:
        raise HTTPException(status_code=503, detail="embedding model unavailable") from exc
    except RerankerUnavailable as exc:
        raise HTTPException(status_code=503, detail="reranker unavailable") from exc


@app.get("/api/health")
def health() -> dict[str, str]:
    try:
        with psycopg.connect(settings.database_url, connect_timeout=3) as conn:
            conn.execute("SELECT 1")
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="database unavailable") from exc
    return {"status": "ok"}


@app.get("/api/search")
def search(
    request: Request,
    q: Annotated[str, Query(min_length=2, max_length=500)],
    variant: VariantName | None = None,
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
) -> SearchResponse:
    name = variant or settings.retrieval_variant
    with unavailable_as_503(), connect() as conn:
        result = request.app.state.retriever.search(conn, q, VARIANTS[name], limit)
    return SearchResponse(
        variant=name,
        searched_text=result.searched_text,
        confidence=result.confidence,
        relevant=result.confidence >= VARIANTS[name].threshold,
        results=[SearchHit.from_hit(hit) for hit in result.hits],
    )


@app.post("/api/answer")
def answer(request: Request, body: AnswerRequest) -> AnswerResponse:
    with unavailable_as_503():
        result = request.app.state.answers.ask(body.question)
    return AnswerResponse.from_result(result)
