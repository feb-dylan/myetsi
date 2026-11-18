import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import app
from app.utils.audio import AudioFormat, parse_content_type, sniff_format

URL = "/api/speech/upload"

# Minimal headers per container; the endpoint only sniffs the first bytes.
WEBM = b"\x1a\x45\xdf\xa3" + b"\x00" * 100
OGG = b"OggS" + b"\x00" * 100
WAV = b"RIFF" + b"\x24\x00\x00\x00" + b"WAVE" + b"\x00" * 100
MP4 = b"\x00\x00\x00\x20" + b"ftyp" + b"M4A " + b"\x00" * 100


@pytest.fixture
def client():
    yield TestClient(app)
    app.dependency_overrides.clear()


def post(client: TestClient, body: bytes, content_type: str | None):
    headers = {"Content-Type": content_type} if content_type else {}
    return client.post(URL, content=body, headers=headers)


@pytest.mark.parametrize(
    ("body", "content_type", "fmt"),
    [
        (WEBM, "audio/webm;codecs=opus", "webm"),
        (OGG, "audio/ogg; codecs=opus", "ogg"),
        (MP4, "audio/mp4", "mp4"),
        (MP4, "audio/x-m4a", "mp4"),
        (WAV, "audio/wav", "wav"),
    ],
)
def test_valid_upload(client, body, content_type, fmt):
    response = post(client, body, content_type)
    assert response.status_code == 200
    assert response.json() == {
        "status": "received",
        "format": fmt,
        "content_type": parse_content_type(content_type),
        "size_bytes": len(body),
    }


@pytest.mark.parametrize("content_type", ["text/plain", "image/png", "video/mp4", None])
def test_unsupported_type(client, content_type):
    response = post(client, WEBM, content_type)
    assert response.status_code == 415
    assert response.json()["detail"]["code"] == "unsupported_type"


def test_content_mismatch(client):
    # Declared webm, but the bytes are a PNG.
    response = post(client, b"\x89PNG\r\n\x1a\n" + b"\x00" * 50, "audio/webm")
    assert response.status_code == 415
    assert response.json()["detail"]["code"] == "content_mismatch"


def test_empty_body(client):
    response = post(client, b"", "audio/webm")
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "empty"


def test_too_large(client):
    app.dependency_overrides[get_settings] = lambda: Settings(max_upload_bytes=50)
    response = post(client, WEBM, "audio/webm")
    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "too_large"


def test_exactly_at_limit_is_accepted(client):
    app.dependency_overrides[get_settings] = lambda: Settings(max_upload_bytes=len(WEBM))
    assert post(client, WEBM, "audio/webm").status_code == 200


def test_too_large_while_streaming_without_content_length(client):
    """Chunked upload with no Content-Length must still be cut off."""
    app.dependency_overrides[get_settings] = lambda: Settings(max_upload_bytes=50)

    def chunks():
        yield WEBM[:40]
        yield WEBM[40:]

    response = client.post(URL, content=chunks(), headers={"Content-Type": "audio/webm"})
    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "too_large"


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (WEBM, AudioFormat.WEBM),
        (OGG, AudioFormat.OGG),
        (WAV, AudioFormat.WAV),
        (MP4, AudioFormat.MP4),
        (b"RIFF\x00\x00\x00\x00AVI ", None),
        (b"", None),
    ],
)
def test_sniff_format(data, expected):
    assert sniff_format(data) == expected
