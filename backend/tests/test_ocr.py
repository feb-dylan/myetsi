"""Image OCR API and service tests."""

import io
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.core.config import get_settings
from app.main import create_app
from app.services.document_processing import DocumentError, process_document
from app.services.ocr import OcrService, sniff_image_format, tesseract_available


def _make_png_bytes(text: str = "Photosynthesis Grade 12") -> bytes:
    img = Image.new("RGB", (600, 140), "white")
    draw = ImageDraw.Draw(img)
    draw.text((24, 50), text, fill="black")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_blank_png() -> bytes:
    img = Image.new("RGB", (100, 100), "white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_sniff_image_format():
    png = _make_png_bytes()
    assert sniff_image_format(png) == "png"
    assert sniff_image_format(b"\xff\xd8\xff\xe0rest") == "jpeg"
    assert sniff_image_format(b"RIFF\x00\x00\x00\x00WEBP") == "webp"
    assert sniff_image_format(b"not-an-image") is None


def test_ocr_endpoint_unavailable():
    app = create_app()
    with TestClient(app) as client:
        app.state.ocr = None
        r = client.post(
            "/api/ocr/extract",
            content=_make_png_bytes(),
            headers={"Content-Type": "image/png"},
        )
    assert r.status_code == 503
    assert r.json()["detail"]["code"] == "ocr_unavailable"


def test_ocr_endpoint_validation():
    app = create_app()
    with TestClient(app) as client:
        app.state.ocr = OcrService(get_settings())

        r = client.post("/api/ocr/extract", content=b"abc", headers={"Content-Type": "text/plain"})
        assert r.status_code == 415
        assert r.json()["detail"]["code"] == "unsupported_type"

        r = client.post("/api/ocr/extract", content=b"", headers={"Content-Type": "image/png"})
        assert r.status_code == 400
        assert r.json()["detail"]["code"] == "empty"

        r = client.post(
            "/api/ocr/extract", content=b"\xff\xd8\xff\xe0", headers={"Content-Type": "image/png"}
        )
        assert r.status_code == 415
        assert r.json()["detail"]["code"] == "content_mismatch"

        r = client.post(
            "/api/ocr/extract",
            content=b"\x89PNG\r\n\x1a\n" + b"broken",
            headers={"Content-Type": "image/png"},
        )
        assert r.status_code == 422
        assert r.json()["detail"]["code"] == "bad_image"


def test_ocr_endpoint_extracts_text():
    app = create_app()
    with TestClient(app) as client:
        app.state.ocr = OcrService(get_settings())
        with patch("app.services.ocr.ocr_pil_image", return_value="ဆဲလ် နံရံ"):
            r = client.post(
                "/api/ocr/extract",
                content=_make_png_bytes(),
                headers={"Content-Type": "image/png"},
            )
    assert r.status_code == 200
    body = r.json()
    assert body["text"] == "ဆဲလ် နံရံ"
    assert body["language"] == "my"
    assert body["engine"] == "tesseract"


def test_ocr_endpoint_no_text():
    app = create_app()
    with TestClient(app) as client:
        app.state.ocr = OcrService(get_settings())
        with patch("app.services.ocr.ocr_pil_image", return_value="   "):
            r = client.post(
                "/api/ocr/extract",
                content=_make_blank_png(),
                headers={"Content-Type": "image/png"},
            )
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "no_text"


def test_ocr_real_tesseract_if_installed():
    if not tesseract_available():
        import pytest

        pytest.skip("Tesseract with mya not installed")
    service = OcrService(get_settings())
    result = service.extract(_make_png_bytes("Biology 123"), lang_hint="en")
    assert "Biology" in result.text
    assert result.language == "en"


def test_document_processing_image_file(tmp_path: Path):
    img_path = tmp_path / "page.png"
    img_path.write_bytes(_make_png_bytes())
    with (
        patch("app.services.document_processing.ocr_available", return_value=True),
        patch("app.services.document_processing.ocr_pil_image", return_value="အခန်း ၁\nဆဲလ် ဖွဲ့စည်းပုံ"),
    ):
        doc = process_document(img_path)
    assert doc.pages_ocr == 1
    assert doc.chunks[0].content == "ဆဲလ် ဖွဲ့စည်းပုံ" or "ဆဲလ်" in doc.chunks[0].content

    with patch("app.services.document_processing.ocr_available", return_value=False):
        try:
            process_document(img_path)
            raise AssertionError("Expected DocumentError")
        except DocumentError as exc:
            assert "OCR is not available" in str(exc)
