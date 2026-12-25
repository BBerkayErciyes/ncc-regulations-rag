import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, model_validator


class Expected(BaseModel):
    """An article that answers the question, or a section of a document without articles."""

    document: str  # last part of the source URL
    article: str | None = None
    section: str | None = None

    @model_validator(mode="after")
    def exactly_one_target(self) -> "Expected":
        if (self.article is None) == (self.section is None):
            raise ValueError("give either an article or a section")
        return self

    def matches(self, source_url: str, article: str | None, heading: str | None) -> bool:
        if source_url.rstrip("/").rsplit("/", 1)[-1] != self.document:
            return False
        if self.article is not None:
            return article == self.article
        return article is None and heading == self.section


class Question(BaseModel):
    id: str
    language: Literal["tr", "en"]
    split: Literal["tune", "report"]
    status: Literal["unverified", "ai-reviewed", "verified"]  # verified: by a person
    question: str
    answerable: bool
    # Any one of these is a correct result.
    expected: list[Expected]
    note: str

    @model_validator(mode="after")
    def expected_only_when_answerable(self) -> "Question":
        if self.answerable != bool(self.expected):
            raise ValueError("answerable questions need expected articles, others must have none")
        return self


def load_questions(path: Path) -> list[Question]:
    questions = [Question(**item) for item in json.loads(path.read_text(encoding="utf-8"))]
    if len({question.id for question in questions}) != len(questions):
        raise ValueError("question ids are not unique")
    return questions
