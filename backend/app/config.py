from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # The CLI is run from the repo root or from backend/.
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"), env_ignore_empty=True, extra="ignore"
    )

    database_url: str = "postgresql://ncc@127.0.0.1:5433/ncc_regulations"

    ollama_url: str = "http://127.0.0.1:11434"
    embedding_model: str = "bge-m3"
    translation_model: str = "translategemma:4b"
    retrieval_variant: str = "dense"
    # Below this cosine similarity a question is not answered (ADR 1).
    dense_threshold: float = 0.5094

    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-3.5-flash-lite"

    # Questions one client may ask in any 60 seconds. 0 turns the limit off.
    answer_rate_limit: int = Field(default=5, ge=0)

    list_url: str = "https://ncc.metu.edu.tr/node/792"
    user_agent: str = "ncc-regulations-rag/0.1"
    # Lower bound; a longer Crawl-delay in robots.txt wins.
    min_request_delay: float = 5.0


settings = Settings()
