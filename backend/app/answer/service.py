"""Answers a question from the regulations, or refuses."""

import logging
import random
import time
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from typing import Literal

import psycopg

from app.answer.context import Article, expand_to_articles
from app.answer.prompt import build_prompt
from app.answer.provider import LLMError, LLMProvider, ModelAnswer, Prompt
from app.retrieval.language import is_turkish
from app.retrieval.service import VARIANTS, Retriever

log = logging.getLogger(__name__)

HITS = 5
MAX_ATTEMPTS = 3
# If the provider asks for a longer pause, the user gets the articles instead of waiting.
MAX_PAUSE_SECONDS = 8

DISCLAIMERS = {
    "Turkish": "Bu yanıt bilgilendirme amaçlıdır. Yönetmeliklerin Türkçe metni bağlayıcıdır.",
    "English": "This answer is for information only. The Turkish version of the regulations is "
    "binding.",
}

Status = Literal["answered", "refused", "llm_unavailable"]


@dataclass(frozen=True)
class AnswerResult:
    status: Status
    disclaimer: str
    confidence: float
    answer: str | None = None
    citations: list[Article] = field(default_factory=list)
    # The articles that were found. Empty when the threshold gate refused.
    articles: list[Article] = field(default_factory=list)


class AnswerService:
    def __init__(
        self,
        retriever: Retriever,
        provider: LLMProvider,
        connect: Callable[[], AbstractContextManager[psycopg.Connection]],
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._retriever = retriever
        self._provider = provider
        self._connect = connect
        self._sleep = sleep

    def ask(self, question: str) -> AnswerResult:
        language = "Turkish" if is_turkish(question) else "English"
        disclaimer = DISCLAIMERS[language]
        variant = VARIANTS["dense"]
        # The connection is closed before the slow call to the model.
        with self._connect() as conn:
            found = self._retriever.search(conn, question, variant, HITS)
            passed = bool(found.hits) and found.confidence >= variant.threshold
            articles = expand_to_articles(conn, found.hits) if passed else []
        if not articles:
            return AnswerResult("refused", disclaimer, found.confidence)

        output = self._generate(build_prompt(question, articles, language))
        if output is None:
            return AnswerResult("llm_unavailable", disclaimer, found.confidence, articles=articles)
        if not output.answerable:
            return AnswerResult("refused", disclaimer, found.confidence, articles=articles)
        return AnswerResult(
            "answered",
            disclaimer,
            found.confidence,
            answer=output.answer.strip(),
            citations=[article for article in articles if article.id in output.cited_ids],
            articles=articles,
        )

    def _generate(self, prompt: Prompt) -> ModelAnswer | None:
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                output = self._provider.generate(prompt)
                check_output(output, prompt.article_ids)
                return output
            except LLMError as exc:
                log.warning("answer attempt %d of %d failed: %s", attempt, MAX_ATTEMPTS, exc)
                pause = exc.retry_after or 2 ** (attempt - 1) + random.random()
                if not exc.retryable or attempt == MAX_ATTEMPTS or pause > MAX_PAUSE_SECONDS:
                    return None
            self._sleep(pause)
        return None


def check_output(output: ModelAnswer, article_ids: list[str]) -> None:
    """Raise LLMError unless the output is a refusal or an answer with valid citations."""
    if not output.answerable:
        return
    if not output.answer.strip():
        raise LLMError("the answer is empty")
    if not output.cited_ids:
        raise LLMError("the answer has no citation")
    if not set(output.cited_ids) <= set(article_ids):
        raise LLMError("the answer cites an article that was not sent")
