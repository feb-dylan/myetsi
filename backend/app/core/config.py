"""Application settings, loaded from environment variables / .env."""

from functools import lru_cache
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    # NoDecode: read as a plain comma-separated string instead of JSON.
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "https://localhost:5173",
    ]
    max_upload_bytes: int = 10 * 1024 * 1024
    max_audio_seconds: int = 60

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
