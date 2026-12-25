from collections import Counter
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.answer.context import Article
from app.answer.provider import ModelAnswer, Prompt
from app.answer.service import AnswerResult
from app.evaluation.answers import (
    latest,
    load_records,
    run_answers,
    summarise_answers,
    verdict,
)
from app.evaluation.meter import MeteredProvider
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


def article(document: str, number: str) -> Article:
    url = f"https://x.example/ro/{document}"
    return Article("A1", "Title", url, number, None, None, "Regulation text")


class FakeAnswers:
    def __init__(self, *statuses):
        self.statuses = list(statuses)
        self.asked = []

    def ask(self, question):
        self.asked.append(question)
        status = self.statuses.pop(0)
        if status == "gate":
            return AnswerResult("refused", "", 0.4)
        found = [article("dorms", "1")]
        if status == "answered":
            return AnswerResult(status, "", 0.7, "Yes.", found, found)
        return AnswerResult(status, "", 0.7, articles=found)


def questions(*expected_articles):
    return [
        QUESTIONS[0].model_copy(
            update={
                "id": f"q{index}",
                "question": f"Question {index}?",
                "answerable": number is not None,
                "expected": [Expected(document="dorms", article=number)] if number else [],
            }
        )
        for index, number in enumerate(expected_articles)
    ]


class FakeModel:
    model = "test"
    thinking_level = "low"

    def __init__(self):
        self.made = 0

    def generate(self, prompt):
        self.made += 1
        return ModelAnswer(
            answerable=True, answer=f"Reply {self.made}", conditions=[], cited_ids=["A1"]
        )

    def to_english(self, question):
        self.made += 1
        return f"Translation {self.made}"


def meter(model=None, cache=None, sleep=lambda _: None):
    return MeteredProvider(model or FakeModel(), cache, 10, sleep)


def test_meter_reuses_replies_and_keeps_to_the_rate(tmp_path):
    cache, model, pauses = tmp_path / "cache.jsonl", FakeModel(), []
    prompt = Prompt("Rules", "{}", ["A1"])
    first = meter(model, cache, pauses.append)
    # The same request twice for one question is a retry, so it needs a new reply.
    assert [first.generate(prompt).answer for _ in range(2)] == ["Reply 1", "Reply 2"]
    assert first.to_english("Soru?") == "Translation 3"
    assert first.calls == 3
    assert pauses[0] == 0
    assert 5 < pauses[1] <= 6

    second = meter(model, cache)
    assert [second.generate(prompt).answer for _ in range(2)] == ["Reply 1", "Reply 2"]
    second.start_question()
    assert second.generate(prompt).answer == "Reply 1"
    assert (second.calls, model.made) == (1, 3)


def test_answers_are_saved_and_a_later_run_continues(tmp_path):
    asked = questions("1", "1", "1")
    path = tmp_path / "answers.jsonl"

    first = FakeAnswers("gate", "llm_unavailable", "answered")
    assert run_answers(first, asked, "setup", path, meter())
    assert "Regulation text" not in path.read_text(encoding="utf-8")

    with path.open("a", encoding="utf-8") as file:
        file.write('\n{"question_id": "q0", "sta')  # an interrupted write
    second = FakeAnswers("answered")
    assert run_answers(second, asked, "setup", path, meter())
    assert second.asked == ["Question 1?"]
    records = latest(load_records(path), asked, "setup")
    assert [records[q.id].status for q in asked] == ["refused", "answered", "answered"]

    other = FakeAnswers("gate", "gate", "gate")
    assert run_answers(other, asked, "another setup", path, meter())
    assert len(other.asked) == 3


def test_run_stops_when_the_model_keeps_failing(tmp_path):
    answers = FakeAnswers(*["llm_unavailable"] * 4)
    path = tmp_path / "answers.jsonl"
    assert not run_answers(answers, questions(*"1111"), "setup", path, meter())
    assert len(answers.asked) == 3


def test_answer_summary_and_verdicts(tmp_path):
    asked = questions("1", "2", "1", "2", "1", None, None, None)
    statuses = ["answered", "answered", "refused", "gate", "llm_unavailable"]
    statuses += ["gate", "refused", "answered"]
    path = tmp_path / "answers.jsonl"
    run_answers(FakeAnswers(*statuses), asked, "setup", path, meter())
    records = latest(load_records(path), asked, "setup")

    summary = summarise_answers(asked, records)
    del summary["median_seconds"], summary["max_seconds"]
    assert summary == {
        "questions": 8,
        "unanswerable": 3,
        "correct_refusals": 2,
        "correct_refusals_by_gate": 1,
        "wrongly_answered": 1,
        "answerable": 5,
        "expected_article_sent": 3,
        "answered": 2,
        "answers_citing_expected": 1,
        "false_refusals": 2,
        "false_refusals_by_gate": 1,
        "false_refusals_expected_article_sent": 1,
        "llm_unavailable": 1,
        "llm_calls": 0,
    }
    assert [verdict(q, records[q.id]) for q in asked] == [
        "answered, cites an expected article",
        "answered, cites OTHER articles",
        "false refusal, by the model",
        "false refusal, by the threshold",
        "no answer: model unavailable",
        "correct refusal, by the threshold",
        "correct refusal, by the model",
        "answered, but labelled as not answerable",
    ]
