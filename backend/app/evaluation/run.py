"""Run the question set through the retrieval variants and summarise the outcome."""

import time
from dataclasses import asdict, dataclass
from itertools import zip_longest

import psycopg

from app.evaluation.metrics import (
    apply_threshold,
    latency_summary,
    mean_reciprocal_rank,
    recall_at,
    separation,
    tune_threshold,
)
from app.evaluation.questions import Question
from app.retrieval.search import Hit
from app.retrieval.service import CANDIDATES, VARIANTS, Retriever


@dataclass(frozen=True)
class Outcome:
    question: Question
    rank: int | None  # of the first correct result
    confidence: float
    latency_ms: float
    timings_ms: dict[str, float]
    searched_text: str
    top: list[str]


def label(hit: Hit) -> str:
    slug = hit.source_url.rsplit("/", 1)[-1]
    place = f"article {hit.article_number}" if hit.article_number else hit.heading or "introduction"
    return f"{slug}: {place}"


def first_correct_rank(question: Question, hits: list[Hit]) -> int | None:
    for rank, hit in enumerate(hits, start=1):
        if any(
            expected.matches(hit.source_url, hit.article_number, hit.heading)
            for expected in question.expected
        ):
            return rank
    return None


def run_variant(
    conn: psycopg.Connection, retriever: Retriever, name: str, questions: list[Question]
) -> list[Outcome]:
    variant = VARIANTS[name]
    # Loading models is not part of a normal request.
    retriever.search(conn, "Isınma sorusu nedir?", variant, 1)
    outcomes = []
    for question in interleave(questions):
        start = time.perf_counter()
        result = retriever.search(conn, question.question, variant, CANDIDATES)
        latency = (time.perf_counter() - start) * 1000
        outcomes.append(
            Outcome(
                question=question,
                rank=first_correct_rank(question, result.hits),
                confidence=result.confidence,
                latency_ms=latency,
                timings_ms=result.timings_ms,
                searched_text=result.searched_text,
                top=[label(hit) for hit in result.hits[:5]],
            )
        )
    return outcomes


def interleave(questions: list[Question]) -> list[Question]:
    """Alternate languages, so that neither benefits from models being warm for it."""
    by_language = [[q for q in questions if q.language == lang] for lang in ("tr", "en")]
    return [q for pair in zip_longest(*by_language) for q in pair if q is not None]


def ranking_summary(outcomes: list[Outcome]) -> dict[str, float]:
    ranks = [outcome.rank for outcome in outcomes if outcome.question.answerable]
    return {
        "questions": len(ranks),
        "recall@1": round(recall_at(ranks, 1), 3),
        "recall@5": round(recall_at(ranks, 5), 3),
        "mrr": round(mean_reciprocal_rank(ranks), 3),
        **latency_summary([outcome.latency_ms for outcome in outcomes]),
    }


def confidences(outcomes: list[Outcome]) -> tuple[list[float], list[float]]:
    return (
        [o.confidence for o in outcomes if o.question.answerable],
        [o.confidence for o in outcomes if not o.question.answerable],
    )


def refusal_summary(outcomes: list[Outcome]) -> dict:
    halves = {
        split: confidences([o for o in outcomes if o.question.split == split])
        for split in ("tune", "report")
    }
    threshold = tune_threshold(*halves["tune"])
    summary: dict = {"threshold": round(threshold, 4)}
    for split, scores in halves.items():
        refusal = apply_threshold(threshold, *scores)
        counts = asdict(refusal)
        del counts["threshold"]
        summary[split] = counts | {"balanced_accuracy": round(refusal.balanced_accuracy, 3)}
    summary["auc_all"] = round(separation(*confidences(outcomes)), 3)
    return summary


def summarise(outcomes: list[Outcome]) -> dict:
    groups = {
        "all": outcomes,
        "tr": [o for o in outcomes if o.question.language == "tr"],
        "en": [o for o in outcomes if o.question.language == "en"],
        "tune": [o for o in outcomes if o.question.split == "tune"],
        "report": [o for o in outcomes if o.question.split == "report"],
    }
    return {
        "ranking": {name: ranking_summary(group) for name, group in groups.items()},
        "refusal": refusal_summary(outcomes),
    }
