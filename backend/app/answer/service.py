"""Answers a question from the regulations, or refuses."""

import logging
import random
import string
import time
import unicodedata
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from typing import Literal

import psycopg

from app.answer.context import Article, expand_to_articles
from app.answer.prompt import build_prompt
from app.answer.provider import LLMError, LLMProvider, ModelAnswer, Prompt
from app.config import settings
from app.retrieval.language import is_turkish
from app.retrieval.search import Hit
from app.retrieval.service import CANDIDATES, VARIANTS, Retriever, fuse

log = logging.getLogger(__name__)

# With the circumflex of words like "kâğıt". The regulations use no other letters.
ALPHABET = frozenset(string.ascii_letters + "çğıöşüâîûÇĞİÖŞÜÂÎÛ")
MAX_ATTEMPTS = 3
# Someone is waiting for the answer, so a longer pause asked by the provider is cut to this.
MAX_PAUSE_SECONDS = 8

DISCLAIMERS = {
    "Turkish": "Bu yanıt bilgilendirme amaçlıdır. Yönetmeliklerin Türkçe metni bağlayıcıdır.",
    "English": "This answer is for information only. The Turkish version of the regulations is "
    "binding.",
}

Status = Literal["answered", "refused", "llm_unavailable"]


@dataclass(frozen=True)
class AnswerOptions:
    """What ADR 2 compares. The defaults are what it chose."""

    # Chunks that are expanded to articles and sent.
    hits: int = 8
    threshold: float = settings.dense_threshold
    # Also search with an English translation of a Turkish question.
    translate: bool = True
    thinking_level: str = "medium"


@dataclass(frozen=True)
class AnswerResult:
    status: Status
    disclaimer: str
    confidence: float
    answer: str | None = None
    citations: list[Article] = field(default_factory=list)
    # The articles that were found. Empty when the threshold gate refused.
    articles: list[Article] = field(default_factory=list)
    # What the answer depends on.
    conditions: list[str] = field(default_factory=list)


class AnswerService:
    def __init__(
        self,
        retriever: Retriever,
        provider: LLMProvider,
        connect: Callable[[], AbstractContextManager[psycopg.Connection]],
        options: AnswerOptions = AnswerOptions(),
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._retriever = retriever
        self._provider = provider
        self._connect = connect
        self._options = options
        self._sleep = sleep

    def ask(self, question: str) -> AnswerResult:
        language = "Turkish" if is_turkish(question) else "English"
        disclaimer = DISCLAIMERS[language]
        hits, confidence = self._search(question)
        if not hits or confidence < self._options.threshold:
            return AnswerResult("refused", disclaimer, confidence)
        if self._options.translate and language == "Turkish":
            hits = self._add_translated_search(question, hits)
        with self._connect() as conn:
            articles = expand_to_articles(conn, hits[: self._options.hits])
        if not articles:  # the document was ingested again since the search
            return AnswerResult("refused", disclaimer, confidence)

        output = self._generate(build_prompt(question, articles, language))
        if output is None:
            return AnswerResult("llm_unavailable", disclaimer, confidence, articles=articles)
        if not output.answerable:
            return AnswerResult("refused", disclaimer, confidence, articles=articles)
        return AnswerResult(
            "answered",
            disclaimer,
            confidence,
            answer=output.answer.strip(),
            conditions=[point.strip() for point in output.conditions if point.strip()],
            # The articles are in the order of the search, best first, whatever the model wrote.
            citations=[article for article in articles if article.id in output.cited_ids],
            articles=articles,
        )

    # No connection is held during the slow calls to the model.
    def _search(self, text: str) -> tuple[list[Hit], float]:
        with self._connect() as conn:
            found = self._retriever.search(conn, text, VARIANTS["dense"], CANDIDATES)
        return found.hits, found.confidence

    def _add_translated_search(self, question: str, hits: list[Hit]) -> list[Hit]:
        try:
            english = self._provider.to_english(question)
        except LLMError as exc:
            log.warning("searching without a translation: %s", exc)
            return hits
        return fuse(hits, self._search(english)[0])

    def _generate(self, prompt: Prompt) -> ModelAnswer | None:
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                output = self._provider.generate(prompt)
                check_output(output, prompt.article_ids)
                return output
            except LLMError as exc:
                log.warning("answer attempt %d of %d failed: %s", attempt, MAX_ATTEMPTS, exc)
                if not exc.retryable or attempt == MAX_ATTEMPTS:
                    return None
                pause = exc.retry_after or 2 ** (attempt - 1) + random.random()
            self._sleep(min(pause, MAX_PAUSE_SECONDS))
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
    if not all(map(is_readable, [output.answer, *output.conditions])):
        raise LLMError("the answer has letters of another language")


def is_readable(text: str) -> bool:
    """Whether all letters are used in Turkish or English.

    The model sometimes slips into another script, or writes other Latin letters for Turkish ones.
    Digits, signs and punctuation do not matter.
    """
    letters = (char for char in unicodedata.normalize("NFC", text) if char.isalpha())
    return all(char in ALPHABET for char in letters)
