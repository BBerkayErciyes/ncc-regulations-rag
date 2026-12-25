"""What the answer service needs from a language model, whoever provides it."""

from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel


class ModelAnswer(BaseModel):
    answerable: bool
    # The direct answer, in a sentence or two.
    answer: str
    # What it depends on, one point each.
    conditions: list[str]
    cited_ids: list[str]


@dataclass(frozen=True)
class Prompt:
    instructions: str
    # Untrusted: the question and the documents.
    data: str
    # The only IDs an answer may cite.
    article_ids: list[str]


class LLMError(Exception):
    """The model gave no usable output. `retryable` says whether another attempt may help."""

    def __init__(
        self, message: str, *, retryable: bool = True, retry_after: float | None = None
    ) -> None:
        super().__init__(message)
        self.retryable = retryable
        self.retry_after = retry_after


class LLMProvider(Protocol):
    def generate(self, prompt: Prompt) -> ModelAnswer:
        """One attempt. Raises LLMError when it fails."""
        ...

    def to_english(self, question: str) -> str:
        """One attempt. Raises LLMError when it fails."""
        ...
