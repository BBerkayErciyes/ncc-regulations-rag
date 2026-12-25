import httpx


class TranslationError(Exception):
    pass


# The prompt format published for the translategemma models.
PROMPT = (
    "You are a professional Turkish (tr) to English (en) translator. Your goal is to accurately "
    "convey the meaning and nuances of the original Turkish text while adhering to English "
    "grammar, vocabulary, and cultural sensitivities.\n"
    "Produce only the English translation, without any additional explanations or commentary. "
    "Please translate the following Turkish text into English:\n\n\n{text}"
)


class OllamaTranslator:
    def __init__(
        self, base_url: str, model: str, transport: httpx.BaseTransport | None = None
    ) -> None:
        self.model = model
        self._client = httpx.Client(base_url=base_url, timeout=120, transport=transport)

    def to_english(self, text: str) -> str:
        try:
            response = self._client.post(
                "/api/chat",
                json={
                    "model": self.model,
                    "messages": [{"role": "user", "content": PROMPT.format(text=text)}],
                    "stream": False,
                    "options": {"temperature": 0, "seed": 0, "num_ctx": 1024, "num_predict": 200},
                },
            )
        except httpx.TransportError as exc:
            raise TranslationError(f"cannot reach Ollama: {exc}") from exc
        if response.status_code != 200:
            raise TranslationError(f"Ollama HTTP {response.status_code}: {response.text[:300]}")
        translation = response.json()["message"]["content"].strip()
        if not translation:
            raise TranslationError("empty translation")
        return translation
