from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Literal

import psycopg
from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel

from app.config import settings
from app.db import connect
from app.embed import EmbeddingError, OllamaEmbedder
from app.retrieval.rerank import Reranker, RerankerUnavailable
from app.retrieval.search import Hit
from app.retrieval.service import VARIANTS, Retriever
from app.retrieval.translate import OllamaTranslator

VariantName = Literal[tuple(VARIANTS)]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    if settings.retrieval_variant not in VARIANTS:
        raise ValueError(f"unknown RETRIEVAL_VARIANT: {settings.retrieval_variant}")
    app.state.retriever = Retriever(
        OllamaEmbedder(settings.ollama_url, settings.embedding_model),
        OllamaTranslator(settings.ollama_url, settings.translation_model),
        Reranker(),
    )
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
    try:
        with connect() as conn:
            result = request.app.state.retriever.search(conn, q, VARIANTS[name], limit)
    except psycopg.OperationalError as exc:
        raise HTTPException(status_code=503, detail="database unavailable") from exc
    except EmbeddingError as exc:
        raise HTTPException(status_code=503, detail="embedding model unavailable") from exc
    except RerankerUnavailable as exc:
        raise HTTPException(status_code=503, detail="reranker unavailable") from exc
    return SearchResponse(
        variant=name,
        searched_text=result.searched_text,
        confidence=result.confidence,
        relevant=result.confidence >= VARIANTS[name].threshold,
        results=[SearchHit.from_hit(hit) for hit in result.hits],
    )
