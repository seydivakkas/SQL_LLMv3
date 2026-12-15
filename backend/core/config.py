from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4.1-mini"
    llm_api_key: str = "not-required"
    default_pg_dsn: str = "postgresql://nl2sql_reader:password@localhost:5432/company_db"
    max_estimated_cost: float = 100_000.0
    schema_cache_ttl_seconds: int = 300
