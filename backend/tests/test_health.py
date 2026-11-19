from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import app

client = TestClient(app)


def test_health_ok() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_cors_allows_vite_origin() -> None:
    response = client.options(
        "/api/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_cors_rejects_unknown_origin() -> None:
    response = client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers


def test_env_example_parses(monkeypatch) -> None:
    from pathlib import Path

    for key in ("ASR_NUM_THREADS", "ASR_ENGINE", "NORMALIZE_AUDIO"):
        monkeypatch.delenv(key, raising=False)
    settings = Settings(_env_file=Path(__file__).parent.parent / ".env.example")
    assert settings.asr_num_threads is None
    assert settings.asr_engine == "freococo"
    assert settings.max_audio_seconds == 60


def test_cors_origins_parsed_from_comma_string() -> None:
    settings = Settings(cors_origins="http://a.test, http://b.test")
    assert settings.cors_origins == ["http://a.test", "http://b.test"]
