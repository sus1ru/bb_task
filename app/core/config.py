from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "BB Task API"
    environment: str = "local"
    secret_key: str = Field(default="change-me-to-a-long-random-secret")
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/bb_task"
    upload_batch_size: int = 500
    upload_max_concurrency: int = 4


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

