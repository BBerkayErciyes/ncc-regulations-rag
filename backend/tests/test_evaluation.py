from collections import Counter
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.evaluation.metrics import (
    apply_threshold,
    mean_reciprocal_rank,
    recall_at,
    separation,
    tune_threshold,
)
from app.evaluation.questions import Expected, Question, load_questions
from app.evaluation.run import first_correct_rank, interleave
from app.retrieval.search import Hit

QUESTIONS = load_questions(Path(__file__).parent.parent / "eval" / "questions.json")


def hit(document: str, article: str | None, heading: str | None = None) -> Hit:
    return Hit(1, "Title", f"https://x.example/ro/{document}", article, heading, None, None, "", 0)


def test_question_set_is_balanced():
    assert Counter(q.language for q in QUESTIONS) == {"tr": 25, "en": 25}
    assert Counter((q.split, q.answerable) for q in QUESTIONS) == {
        ("tune", True): 20,
        ("report", True): 20,
        ("tune", False): 5,
        ("report", False): 5,
    }
    order = [q.language for q in interleave(QUESTIONS)]
    assert order == ["tr", "en"] * 25


def test_ranking_metrics():
    ranks = [1, 3, None, 6]
    assert recall_at(ranks, 1) == 0.25
    assert recall_at(ranks, 5) == 0.5
    assert mean_reciprocal_rank(ranks) == pytest.approx((1 + 1 / 3 + 1 / 6) / 4)


def test_separation():
    assert separation([3, 4], [1, 2]) == 1
    assert separation([1, 2], [1, 2]) == 0.5


def test_threshold_is_tuned_in_the_widest_best_gap():
    threshold = tune_threshold([0.6, 0.8, 0.9], [0.1, 0.2])
    assert threshold == pytest.approx(0.4)

    refusal = apply_threshold(threshold, [0.3, 0.7], [0.2, 0.5])
    assert (refusal.refused_answerable, refusal.refused_unanswerable) == (1, 1)
    assert refusal.balanced_accuracy == 0.5


def test_correct_rank_needs_the_right_document_and_article():
    question = QUESTIONS[0].model_copy(
        update={
            "expected": [
                Expected(document="dorms", article="1"),
                Expected(document="extra", section="More Time"),
            ]
        }
    )
    hits = [
        hit("other", "1"),
        hit("dorms", "11"),
        hit("extra", None, "More Time"),
        hit("dorms", "1"),
    ]
    assert first_correct_rank(question, hits) == 3
    assert first_correct_rank(question, hits[:2]) is None


def test_inconsistent_labels_are_rejected():
    data = QUESTIONS[0].model_dump()
    with pytest.raises(ValidationError):
        Question(**data | {"answerable": False})
    with pytest.raises(ValidationError):
        Expected(document="dorms")
