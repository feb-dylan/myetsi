"""Application settings, loaded from environment variables / .env."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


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

    # --- Speech-to-text ---
    asr_engine: Literal["freococo", "none"] = "freococo"
    # Relative paths are resolved against backend/.
    asr_model_dir: Path = Path("models/freococo-myanmar_asr")
    asr_num_threads: int | None = None  # None = PyTorch default (all cores)
    max_concurrent_transcriptions: int = 1
    silence_threshold_dbfs: float = -45.0
    normalize_audio: bool = True

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("asr_num_threads", mode="before")
    @classmethod
    def empty_is_none(cls, value: object) -> object:
        # `ASR_NUM_THREADS=` (blank, as in .env.example) means "use the default".
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @property
    def asr_model_path(self) -> Path:
        path = self.asr_model_dir
        return path if path.is_absolute() else BACKEND_DIR / path


@lru_cache
def get_settings() -> Settings:
    return Settings()
