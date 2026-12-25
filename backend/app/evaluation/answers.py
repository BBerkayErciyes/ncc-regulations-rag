"""Run the question set through the whole answer pipeline and summarise the outcome."""

import hashlib
import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from statistics import median

from app.answer.context import Article
from app.answer.service import AnswerService
from app.evaluation.meter import MeteredProvider
from app.evaluation.questions import Question

MAX_CONSECUTIVE_FAILURES = 3


@dataclass(frozen=True)
class Place:
    """An article without its text."""

    document: str
    source_url: str
    article: str | None
    title: str | None

    @classmethod
    def of(cls, article: Article) -> "Place":
        return cls(article.document_title, article.source_url, article.number, article.title)

    def __str__(self) -> str:
        place = f"Article {self.article}" if self.article else None
        return ", ".join(text for text in (self.document, place, self.title) if text)


@dataclass(frozen=True)
class Record:
    question_id: str
    # Identifies the question text and the pipeline, so that a resumed run never mixes two setups.
    key: str
    status: str
    confidence: float
    answer: str | None
    citations: list[Place]
    sent: list[Place]
    # Without waiting for the rate limit.
    seconds: float
    llm_calls: int = 0
    conditions: list[str] = field(default_factory=list)

    @property
    def refused_by_gate(self) -> bool:
        return self.status == "refused" and not self.sent


def record_key(question: Question, setup: str) -> str:
    return hashlib.sha256(f"{setup}\n{question.question}".encode()).hexdigest()[:16]


def load_records(path: Path) -> list[Record]:
    if not path.exists():
        return []
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue  # empty, or cut off when a run was interrupted
        for name in ("citations", "sent"):
            data[name] = [Place(**place) for place in data[name]]
        records.append(Record(**data))
    return records


def latest(records: list[Record], questions: list[Question], setup: str) -> dict[str, Record]:
    keys = {question.id: record_key(question, setup) for question in questions}
    return {r.question_id: r for r in records if keys.get(r.question_id) == r.key}


def run_answers(
    service: AnswerService,
    questions: list[Question],
    setup: str,
    path: Path,
    meter: MeteredProvider,
) -> bool:
    """Ask every question that has no result yet, saving each result at once.

    Questions that ended in llm_unavailable are asked again. Returns False when it gave up because
    the model kept failing, which usually means that a quota is used up.
    """
    done = latest(load_records(path), questions, setup)
    todo = [q for q in questions if q.id not in done or done[q.id].status == "llm_unavailable"]
    print(f"{len(questions) - len(todo)} of {len(questions)} already done", flush=True)
    failures = 0
    for question in todo:
        meter.start_question()
        start = time.perf_counter()
        result = service.ask(question.question)
        own_seconds = time.perf_counter() - start - meter.wall_seconds
        record = Record(
            question_id=question.id,
            key=record_key(question, setup),
            status=result.status,
            confidence=round(result.confidence, 4),
            answer=result.answer,
            citations=[Place.of(article) for article in result.citations],
            sent=[Place.of(article) for article in result.articles],
            seconds=round(own_seconds + meter.model_seconds, 2),
            llm_calls=meter.calls,
            conditions=result.conditions,
        )
        with path.open("a", encoding="utf-8", newline="\n") as file:
            # The newline comes first in case an earlier write was cut off.
            file.write("\n" + json.dumps(asdict(record), ensure_ascii=False))
        print(f"{question.id} {record.status} ({record.seconds} s)", flush=True)
        failures = failures + 1 if record.status == "llm_unavailable" else 0
        if failures == MAX_CONSECUTIVE_FAILURES:
            return False
    return True


def cites_expected(question: Question, places: list[Place]) -> bool:
    return any(
        expected.matches(place.source_url, place.article, place.title)
        for expected in question.expected
        for place in places
    )


def summarise_answers(questions: list[Question], records: dict[str, Record]) -> dict[str, float]:
    pairs = [(q, records[q.id]) for q in questions if q.id in records]
    answerable = [(q, r) for q, r in pairs if q.answerable]
    unanswerable = [r for q, r in pairs if not q.answerable]
    answered = [(q, r) for q, r in answerable if r.status == "answered"]
    false_refusals = [(q, r) for q, r in answerable if r.status == "refused"]
    return {
        "questions": len(pairs),
        "unanswerable": len(unanswerable),
        "correct_refusals": sum(r.status == "refused" for r in unanswerable),
        "correct_refusals_by_gate": sum(r.refused_by_gate for r in unanswerable),
        "wrongly_answered": sum(r.status == "answered" for r in unanswerable),
        "answerable": len(answerable),
        "expected_article_sent": sum(cites_expected(q, r.sent) for q, r in answerable),
        "answered": len(answered),
        "answers_citing_expected": sum(cites_expected(q, r.citations) for q, r in answered),
        "false_refusals": len(false_refusals),
        "false_refusals_by_gate": sum(r.refused_by_gate for _, r in false_refusals),
        "false_refusals_expected_article_sent": sum(
            cites_expected(q, r.sent) for q, r in false_refusals
        ),
        "llm_unavailable": sum(r.status == "llm_unavailable" for _, r in pairs),
        "llm_calls": sum(r.llm_calls for _, r in pairs),
        "median_seconds": round(median(r.seconds for _, r in pairs), 2) if pairs else 0,
        "max_seconds": round(max((r.seconds for _, r in pairs), default=0), 2),
    }


def verdict(question: Question, record: Record) -> str:
    if record.status == "llm_unavailable":
        return "no answer: model unavailable"
    if record.status == "refused":
        kind = "false refusal" if question.answerable else "correct refusal"
        return f"{kind}, by the {'threshold' if record.refused_by_gate else 'model'}"
    if not question.answerable:
        return "answered, but labelled as not answerable"
    cited = cites_expected(question, record.citations)
    return "answered, cites an expected article" if cited else "answered, cites OTHER articles"


def answers_markdown(questions: list[Question], records: dict[str, Record]) -> str:
    lines = [
        "# Answers to review",
        "",
        "Written by the model. The verdicts compare citations with labels that no person has",
        "verified; they do not say whether an answer is correct. Do not commit this file.",
        "",
    ]
    for question in questions:
        if question.id not in records:
            continue
        record = records[question.id]
        expected = "; ".join(f"{e.document}, {e.article or e.section}" for e in question.expected)
        lines += [
            f"## {question.id}: {question.question}",
            "",
            f"- [ ] checked ({verdict(question, record)}; similarity {record.confidence})",
            f"- Expected: {expected or 'no answer in the documents'}. {question.note}",
            "",
        ]
        if record.answer:
            text = [*record.answer.splitlines(), *(f"- {point}" for point in record.conditions)]
            lines += [f"> {line}" for line in text] + [""]
        lines += [f"- Cited: [{place}]({place.source_url})" for place in record.citations]
        if not record.citations and record.sent:
            lines.append("- Articles the model saw: " + "; ".join(map(str, record.sent)))
        lines.append("")
    return "\n".join(lines)
