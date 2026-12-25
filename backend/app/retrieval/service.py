"""Answers "which chunks match this question?" with one of several switchable variants."""

import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace

import psycopg

from app.embed import OllamaEmbedder
from app.retrieval.language import is_turkish
from app.retrieval.rerank import Reranker
from app.retrieval.search import (
    Hit,
    dense_search,
    full_text_search,
    reciprocal_rank_fusion,
)
from app.retrieval.translate import OllamaTranslator, TranslationError

log = logging.getLogger(__name__)

# How many chunks each search contributes, and how many the reranker reads.
CANDIDATES = 20


@dataclass(frozen=True)
class Variant:
    full_text: bool = False
    translate: bool = False
    rerank: bool = False
    # Below this confidence the best match is too weak to answer from (tuned by ncc-eval).
    threshold: float = 0.0


VARIANTS = {
    "dense": Variant(),
    "hybrid": Variant(full_text=True),
    "hybrid-translate": Variant(full_text=True, translate=True),
    "dense-rerank": Variant(rerank=True),
    "hybrid-rerank": Variant(full_text=True, rerank=True),
    "hybrid-translate-rerank": Variant(full_text=True, translate=True, rerank=True),
}


@dataclass(frozen=True)
class SearchResult:
    hits: list[Hit]
    # How sure we are that the best hit is relevant: its reranker score, or without a reranker
    # the highest cosine similarity. Fused ranks say nothing about relevance.
    confidence: float
    searched_text: str
    timings_ms: dict[str, float] = field(default_factory=dict)


class Retriever:
    def __init__(
        self, embedder: OllamaEmbedder, translator: OllamaTranslator, reranker: Reranker
    ) -> None:
        self._embedder = embedder
        self._translator = translator
        self._reranker = reranker

    def search(
        self, conn: psycopg.Connection, question: str, variant: Variant, limit: int
    ) -> SearchResult:
        timings: dict[str, float] = {}
        text = question
        if variant.translate and is_turkish(question):
            with _timed(timings, "translate"):
                text = self._translate(question)
        with _timed(timings, "embed"):
            embedding = self._embedder.embed([text])[0]
        with _timed(timings, "search"):
            hits = dense_search(conn, embedding, CANDIDATES)
            confidence = hits[0].score if hits else 0.0
            if variant.full_text:
                hits = fuse(hits, full_text_search(conn, text, CANDIDATES))
        if variant.rerank and hits:
            with _timed(timings, "rerank"):
                hits = self._rerank(text, hits[:CANDIDATES])
            confidence = hits[0].score
        return SearchResult(hits[:limit], confidence, text, timings)

    def _translate(self, question: str) -> str:
        try:
            return self._translator.to_english(question)
        except TranslationError as exc:
            log.warning("searching with the untranslated question: %s", exc)
            return question

    def _rerank(self, text: str, hits: list[Hit]) -> list[Hit]:
        scores = self._reranker.scores(text, [passage(hit) for hit in hits])
        scored = [replace(hit, score=score) for hit, score in zip(hits, scores, strict=True)]
        return sorted(scored, key=lambda hit: -hit.score)


def fuse(dense: list[Hit], full_text: list[Hit]) -> list[Hit]:
    by_id = {hit.chunk_id: hit for hit in [*full_text, *dense]}
    rankings = [[hit.chunk_id for hit in hits] for hits in (dense, full_text)]
    return [
        replace(by_id[chunk_id], score=score)
        for chunk_id, score in reciprocal_rank_fusion(rankings)
    ]


def passage(hit: Hit) -> str:
    return "\n".join(text for text in (hit.document_title, hit.heading, hit.content) if text)


@contextmanager
def _timed(timings: dict[str, float], stage: str) -> Iterator[None]:
    start = time.perf_counter()
    yield
    timings[stage] = (time.perf_counter() - start) * 1000
