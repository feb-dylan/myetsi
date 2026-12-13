"""Application settings, loaded from environment variables / .env."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # "production" hides the API docs (/docs, /openapi.json). `python -m scripts.serve` sets it.
    app_env: str = "development"
    # NoDecode: read as a plain comma-separated string instead of JSON.
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "https://localhost:5173",
    ]
    # Also accept browser requests whose Origin is this server's own address (app/core/origins.py).
    allow_same_origin: bool = True
    # Phase 9: serve the built website (frontend/dist) from this server, so the site and the
    # API share one address. Empty = API only (development uses the Vite dev server).
    frontend_dist_dir: Path | None = None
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

    # --- Text-to-speech ---
    tts_engine: Literal["myanmartts", "none"] = "myanmartts"
    tts_model_dir: Path = Path("models/freococo-MyanmarTTS")
    # Flow-matching steps: 8 = fast (about real time on a laptop CPU), 12 = model default.
    tts_steps: int = 8
    tts_cfg: float = 3.0
    tts_length_scale: float = 1.15  # >1 slower (1.15 default, 2026-12-13)
    tts_num_threads: int | None = None
    tts_output_sample_rate: int = 22_050
    tts_max_chars: int = 600
    max_concurrent_syntheses: int = 1
    tts_rate_limit_per_client_per_minute: int = 60

    # --- English speech (questions and answers in English) ---
    # Speech-to-text: Whisper (faster-whisper, CTranslate2 int8 on the CPU). "none" = English
    # voice questions are off (typed English questions still work).
    asr_en_engine: Literal["whisper", "none"] = "whisper"
    # base.en: ~1.3 s per question on the dev laptop. small.en is a little more accurate with
    # accents but ~3x slower (~4 s): set ASR_EN_MODEL_DIR=models/faster-whisper-small.en.
    asr_en_model_dir: Path = Path("models/faster-whisper-base.en")
    asr_en_beam_size: int = 1  # 1 = greedy (fastest on a CPU)
    # Text-to-speech: Piper (ONNX). "none" = English answers are text only.
    tts_en_engine: Literal["piper", "none"] = "piper"
    tts_en_model_dir: Path = Path("models/piper-en_US-ljspeech-medium")
    tts_en_length_scale: float = 1.15  # > 1 speaks slower (1.15 default, 2026-12-13)

    # --- Database ---
    # Relative SQLite paths are resolved against backend/. Deployment: Supabase PostgreSQL URL.
    database_url: str = "sqlite:///data/myetsi.db"

    # --- Student accounts (Phase 7) ---
    auth_session_days: int = 30
    auth_cookie_name: str = "myetsi_session"
    # Send the login cookie over HTTPS only. Browsers treat http://localhost as secure, so
    # this works in development too; set false only if a browser refuses it on plain http.
    auth_cookie_secure: bool = True
    # 0 disables a limit.
    auth_login_attempts_per_client: int = 30  # per IP per 5 minutes (school labs share an IP)
    auth_failed_logins_per_username: int = 5  # wrong passwords per username per 15 minutes
    auth_registrations_per_client_per_hour: int = 20
    auth_max_concurrent_password_hashes: int = 2  # Argon2 uses ~19 MB each

    # --- Textbook retrieval (RAG, Phase 6) ---
    embedding_engine: Literal["e5", "none"] = "e5"
    embedding_model_dir: Path = Path("models/intfloat-multilingual-e5-small")
    rag_enabled: bool = True
    rag_top_k: int = 4
    # Cosine similarity (e5) below which a passage is not considered relevant on its own.
    rag_min_similarity: float = 0.79

    # --- OCR (images and scanned PDFs) ---
    ocr_enabled: bool = True
    ocr_tessdata_dir: Path = Path("models/tessdata_best")
    ocr_tesseract_cmd: str | None = None
    ocr_max_image_bytes: int = 10 * 1024 * 1024
    ocr_rate_limit_per_client_per_minute: int = 20

    # --- AI tutor (language model) ---
    # Any OpenAI-compatible chat completions API. "none" disables the tutor (503).
    llm_provider: Literal["openai_compatible", "none"] = "openai_compatible"
    llm_base_url: str = "https://api.sea-lion.ai/v1"
    llm_model: str = "aisingapore/Qwen-SEA-LION-v4.5-27B-IT"
    llm_api_key: SecretStr | None = None
    llm_timeout_seconds: float = 60.0
    llm_max_tokens: int = 800
    llm_temperature: float = 0.3
    # Extra provider-specific request fields (JSON). Default turns off Qwen-style "thinking":
    # SEA-LION v4.5 otherwise spends most tokens reasoning in English before it answers.
    llm_extra_body: dict[str, Any] = {"chat_template_kwargs": {"enable_thinking": False}}

    # Input limits for the tutor. History comes from the browser, so it is capped here.
    tutor_max_question_chars: int = 1000
    tutor_max_message_chars: int = 3000
    tutor_max_history_messages: int = 8
    tutor_max_history_chars: int = 6000
    # --- Library: summaries and quizzes (made once per book, after a helper uploads it) ---
    library_max_upload_bytes: int = 20 * 1024 * 1024
    # Gap between the AI requests that prepare a book, so students can still ask questions
    # meanwhile (the free limit is shared). 12 s = at most 5 of the 10 requests a minute.
    study_seconds_between_requests: float = 12.0
    study_max_tokens: int = 2500

    # Questions per minute. Global default = SEA-LION free limit (10/min for the whole app).
    # 0 disables a limit.
    tutor_rate_limit_per_client_per_minute: int = 5
    tutor_rate_limit_global_per_minute: int = 10

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator(
        "asr_num_threads",
        "tts_num_threads",
        "llm_api_key",
        "frontend_dist_dir",
        "ocr_tesseract_cmd",
        mode="before",
    )
    @classmethod
    def empty_is_none(cls, value: object) -> object:
        # A blank value (e.g. `ASR_NUM_THREADS=` in .env.example) means "not set".
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() == "production"

    @property
    def frontend_dist_path(self) -> Path | None:
        path = self.frontend_dist_dir
        if path is None:
            return None
        return path if path.is_absolute() else BACKEND_DIR / path

    @property
    def asr_model_path(self) -> Path:
        path = self.asr_model_dir
        return path if path.is_absolute() else BACKEND_DIR / path

    @property
    def embedding_model_path(self) -> Path:
        path = self.embedding_model_dir
        return path if path.is_absolute() else BACKEND_DIR / path

    @property
    def database_url_resolved(self) -> str:
        """SQLite URLs with a relative path are made absolute (relative to backend/)."""
        prefix = "sqlite:///"
        if self.database_url.startswith(prefix) and not self.database_url.startswith(prefix + "/"):
            path = Path(self.database_url[len(prefix) :])
            if not path.is_absolute() and str(path) != ":memory:":
                return prefix + (BACKEND_DIR / path).as_posix()
        return self.database_url

    @property
    def database_path_dir(self) -> Path:
        """Folder of the SQLite file (created on start); backend/ for other databases."""
        url = self.database_url_resolved
        if url.startswith("sqlite:///") and ":memory:" not in url:
            return Path(url[len("sqlite:///") :]).parent
        return BACKEND_DIR

    @property
    def tts_model_path(self) -> Path:
        path = self.tts_model_dir
        return path if path.is_absolute() else BACKEND_DIR / path

    @property
    def asr_en_model_path(self) -> Path:
        path = self.asr_en_model_dir
        return path if path.is_absolute() else BACKEND_DIR / path

    @property
    def tts_en_model_path(self) -> Path:
        path = self.tts_en_model_dir
        return path if path.is_absolute() else BACKEND_DIR / path

    @property
    def ocr_tessdata_path(self) -> Path:
        path = self.ocr_tessdata_dir
        return path if path.is_absolute() else BACKEND_DIR / path


@lru_cache
def get_settings() -> Settings:
    return Settings()
