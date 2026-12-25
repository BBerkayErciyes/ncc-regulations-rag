"""Builds the services from the settings."""

from app.answer.gemini import GeminiProvider
from app.answer.service import AnswerService
from app.config import settings
from app.db import connect
from app.embed import OllamaEmbedder
from app.retrieval.rerank import Reranker
from app.retrieval.service import Retriever
from app.retrieval.translate import OllamaTranslator


def build_retriever() -> Retriever:
    return Retriever(
        OllamaEmbedder(settings.ollama_url, settings.embedding_model),
        OllamaTranslator(settings.ollama_url, settings.translation_model),
        Reranker(),
    )


def build_answer_service(retriever: Retriever) -> AnswerService:
    provider = GeminiProvider(settings.gemini_api_key.get_secret_value(), settings.gemini_model)
    return AnswerService(retriever, provider, connect)
