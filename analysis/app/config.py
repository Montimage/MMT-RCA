"""
Application configuration using pydantic-settings.
Settings are loaded from environment variables and .env files.
"""

import logging
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://mmt_rca:mmt_rca_pass@db:5432/mmt_rca"

    # Ollama LLM
    OLLAMA_URL: str = "http://ollama:11434"
    OLLAMA_MODEL: str = "llama3.1"

    # Redis
    REDIS_URL: str = "redis://redis:6379"

    # Logging
    LOG_LEVEL: str = "INFO"

    # Analysis thresholds
    SIMILARITY_THRESHOLD: float = 0.75
    ANOMALY_THRESHOLD: float = 0.60
    TOP_K: int = 5

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()


def configure_logging(settings: Settings) -> None:
    """Configure root logger based on settings."""
    numeric_level = getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO)
    logging.basicConfig(
        level=numeric_level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
