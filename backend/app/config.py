from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # The CLI is run from the repo root or from backend/.
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    database_url: str = "postgresql://ncc@localhost:5433/ncc_regulations"

    ollama_url: str = "http://localhost:11434"
    embedding_model: str = "bge-m3"

    list_url: str = "https://ncc.metu.edu.tr/node/792"
    user_agent: str = "ncc-regulations-rag/0.1"
    # Lower bound; a longer Crawl-delay in robots.txt wins.
    min_request_delay: float = 5.0


settings = Settings()
