import httpx

DIMENSIONS = 1024
BATCH_SIZE = 8
# Chunks stay well under this; a small context keeps VRAM use low on a 4 GB card.
CONTEXT_TOKENS = 2048


class EmbeddingError(Exception):
    pass


class OllamaEmbedder:
    def __init__(
        self, base_url: str, model: str, transport: httpx.BaseTransport | None = None
    ) -> None:
        self.model = model
        # The first request loads the model, which can take a while.
        self._client = httpx.Client(base_url=base_url, timeout=300, transport=transport)

    def __enter__(self) -> "OllamaEmbedder":
        return self

    def __exit__(self, *_: object) -> None:
        self._client.close()

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), BATCH_SIZE):
            vectors += self._embed_batch(texts[start : start + BATCH_SIZE])
        return vectors

    def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        try:
            response = self._client.post(
                "/api/embed",
                json={
                    "model": self.model,
                    "input": texts,
                    # Fail loudly instead of silently embedding half a chunk.
                    "truncate": False,
                    "options": {"num_ctx": CONTEXT_TOKENS},
                },
            )
        except httpx.TransportError as exc:
            raise EmbeddingError(f"cannot reach Ollama: {exc}") from exc
        if response.status_code != 200:
            raise EmbeddingError(f"Ollama HTTP {response.status_code}: {response.text[:300]}")
        vectors = response.json()["embeddings"]
        if len(vectors) != len(texts) or any(len(v) != DIMENSIONS for v in vectors):
            raise EmbeddingError(f"unexpected embedding shape from {self.model}")
        return vectors
