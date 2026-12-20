from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    supabase_url: str
    supabase_anon_key: str
    supabase_service_role_key: str
    upstash_redis_url: str
    gemini_api_key: str = ""
    llm_provider: str = "groq"  # "groq" or "gemini"
    groq_api_key: str = ""
    llm_model: str = "openai/gpt-oss-20b"
    environment: str = "development"

    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
