"""Stands between the answer service and the model while evaluating."""

import hashlib
import json
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path

from app.answer.gemini import TRANSLATION_INSTRUCTIONS, GeminiProvider
from app.answer.provider import ModelAnswer, Prompt


class MeteredProvider:
    """Counts and times the calls, keeps to the rate limit, and remembers replies.

    Two setups that send the same request share the reply, which saves quota and means that they
    differ only by what was changed. The cache file holds no text of the regulations apart from
    what the model repeats, but that is enough to keep it out of the repository.
    """

    def __init__(
        self,
        provider: GeminiProvider,
        cache: Path | None,
        rpm: float,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._provider = provider
        self._cache = cache
        self._interval = 60 / rpm
        self._sleep = sleep
        self._next_call = 0.0
        self._replies: dict[str, dict] = {}
        if cache and cache.exists():
            for line in cache.read_text(encoding="utf-8").splitlines():
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue  # empty, or cut off when a run was interrupted
                self._replies[entry["key"]] = entry
        self.start_question()

    def start_question(self) -> None:
        self.calls = 0
        self.model_seconds = 0.0  # what the calls took when they were made
        self.wall_seconds = 0.0  # what they took now, with waiting or from the cache
        self._asked: Counter[str] = Counter()

    def generate(self, prompt: Prompt) -> ModelAnswer:
        request = [self._provider.thinking_level, prompt.instructions, prompt.data]
        reply = self._reply(request, lambda: self._provider.generate(prompt).model_dump())
        return ModelAnswer(**reply)

    def to_english(self, question: str) -> str:
        return self._reply(
            [TRANSLATION_INSTRUCTIONS, question], lambda: self._provider.to_english(question)
        )

    def _reply(self, request: list[str], call: Callable[[], object]):
        entered = time.perf_counter()
        text = json.dumps([self._provider.model, *request])
        # An invalid answer is asked for again. The second time must not get the first reply.
        self._asked[text] += 1
        key = hashlib.sha256(f"{self._asked[text]} {text}".encode()).hexdigest()
        self.calls += 1
        try:
            if key not in self._replies:
                self._replies[key] = self._call(key, call)
            self.model_seconds += self._replies[key]["seconds"]
            return self._replies[key]["reply"]
        finally:
            self.wall_seconds += time.perf_counter() - entered

    def _call(self, key: str, call: Callable[[], object]) -> dict:
        self._sleep(max(0.0, self._next_call - time.monotonic()))
        self._next_call = time.monotonic() + self._interval
        start = time.perf_counter()
        try:
            reply = call()
        except Exception:
            self.model_seconds += time.perf_counter() - start
            raise
        entry = {"key": key, "seconds": round(time.perf_counter() - start, 2), "reply": reply}
        if self._cache:
            with self._cache.open("a", encoding="utf-8", newline="\n") as file:
                file.write("\n" + json.dumps(entry, ensure_ascii=False))
        return entry
