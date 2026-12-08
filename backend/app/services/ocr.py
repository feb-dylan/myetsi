"""Image and scanned-page OCR using Tesseract + tessdata_best (Burmese + English).

Images are processed in memory only and discarded immediately after text extraction.
Extracted text is never logged.
"""

import io
import os
import shutil
import threading
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from app.core.config import Settings, get_settings
from app.utils.myanmar import is_myanmar_char

ImageFormat = Literal["png", "jpeg", "webp"]

IMAGE_CONTENT_TYPES: dict[str, ImageFormat] = {
    "image/png": "png",
    "image/jpeg": "jpeg",
    "image/jpg": "jpeg",
    "image/webp": "webp",
}

IMAGE_SUFFIXES: set[str] = {".png", ".jpg", ".jpeg", ".webp"}

_MIN_WIDTH_FOR_OCR = 1000
_MAX_IMAGE_SIDE = 4000

_COMMON_TESSERACT_PATHS = (
    Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
    Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
)


class OcrError(ValueError):
    """Expected OCR failure mapped to an HTTP status + stable error code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class OcrResult:
    text: str
    language: Literal["my", "en"]
    processing_ms: int
    engine: str = "tesseract"


def parse_image_content_type(content_type: str | None) -> str:
    return (content_type or "").split(";", 1)[0].strip().lower()


def format_for_image_content_type(content_type: str | None) -> ImageFormat | None:
    return IMAGE_CONTENT_TYPES.get(parse_image_content_type(content_type))


def sniff_image_format(data: bytes) -> ImageFormat | None:
    """Identify image format from magic bytes rather than trusting headers or extensions."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def resolve_tesseract_cmd(explicit: str | None = None) -> str | None:
    """Find the tesseract binary, checking common Windows install locations if not on PATH."""
    if explicit and Path(explicit).is_file():
        return explicit
    on_path = shutil.which("tesseract")
    if on_path:
        return on_path
    local_app = os.environ.get("LOCALAPPDATA")
    candidates = list(_COMMON_TESSERACT_PATHS)
    if local_app:
        candidates.append(Path(local_app) / "Programs" / "Tesseract-OCR" / "tesseract.exe")
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


def resolve_tessdata_dir(tessdata_dir: Path | None = None) -> Path | None:
    """Return the tessdata directory if it contains traineddata files."""
    if tessdata_dir is None:
        tessdata_dir = get_settings().ocr_tessdata_path
    if tessdata_dir.is_dir() and any(tessdata_dir.glob("*.traineddata")):
        return tessdata_dir
    return None


def _tessdata_config(tessdata_dir: Path | None, *, psm: int | None = None) -> str:
    parts: list[str] = []
    if tessdata_dir is not None:
        resolved = tessdata_dir.resolve().as_posix()
        if " " in resolved:
            os.environ["TESSDATA_PREFIX"] = resolved
        else:
            parts.append(f"--tessdata-dir {resolved}")
    if psm is not None:
        parts.append(f"--psm {psm}")
    return " ".join(parts)


def tesseract_available(
    *, tesseract_cmd: str | None = None, tessdata_dir: Path | None = None
) -> bool:
    """True when pytesseract, Pillow, the Tesseract binary and Burmese `mya` data are ready."""
    try:
        import PIL  # noqa: F401
        import pytesseract
    except ImportError:
        return False

    cmd = resolve_tesseract_cmd(tesseract_cmd)
    if not cmd:
        return False
    pytesseract.pytesseract.tesseract_cmd = cmd
    td = resolve_tessdata_dir(tessdata_dir)
    try:
        langs = pytesseract.get_languages(config=_tessdata_config(td))
    except Exception:
        return False
    return "mya" in langs


def preprocess_pil_image(image):
    """Improve contrast and scale small phone photos so Tesseract reads Myanmar script cleanly."""
    from PIL import Image, ImageOps

    image = ImageOps.exif_transpose(image)
    w, h = image.size
    if w <= 0 or h <= 0:
        raise OcrError("bad_image", "Image has zero dimensions.")
    if w > _MAX_IMAGE_SIDE or h > _MAX_IMAGE_SIDE:
        image.thumbnail((_MAX_IMAGE_SIDE, _MAX_IMAGE_SIDE), Image.Resampling.LANCZOS)
    elif w < _MIN_WIDTH_FOR_OCR:
        scale = min(2.5, _MIN_WIDTH_FOR_OCR / w)
        image = image.resize((round(w * scale), round(h * scale)), Image.Resampling.LANCZOS)

    gray = ImageOps.grayscale(image)
    return ImageOps.autocontrast(gray, cutoff=1)


def _detect_language(text: str) -> Literal["my", "en"]:
    myanmar = sum(1 for ch in text if is_myanmar_char(ch))
    latin = sum(1 for ch in text if ch.isascii() and ch.isalpha())
    if myanmar == 0 and latin == 0:
        return "my"
    return "my" if myanmar >= (myanmar + latin) / 3 else "en"


def _tesseract_lang(lang_hint: Literal["auto", "my", "en"]) -> str:
    if lang_hint == "en":
        return "eng+mya"
    return "mya+eng"


def ocr_pil_image(
    image,
    *,
    lang_hint: Literal["auto", "my", "en"] = "auto",
    tesseract_cmd: str | None = None,
    tessdata_dir: Path | None = None,
) -> str:
    """Run Tesseract OCR on a PIL Image without normalizing/chunking (shared with PDF OCR)."""
    import pytesseract

    cmd = resolve_tesseract_cmd(tesseract_cmd)
    if not cmd:
        raise OcrError("ocr_unavailable", "OCR is not available right now.")
    pytesseract.pytesseract.tesseract_cmd = cmd
    td = resolve_tessdata_dir(tessdata_dir)
    prepared = preprocess_pil_image(image)
    config = _tessdata_config(td, psm=6)
    return pytesseract.image_to_string(
        prepared,
        lang=_tesseract_lang(lang_hint),
        config=config,
        timeout=30,
    )


class OcrService:
    """In-memory image OCR service with bounded concurrency for CPU safety."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.tesseract_cmd = resolve_tesseract_cmd(settings.ocr_tesseract_cmd)
        self.tessdata_dir = resolve_tessdata_dir(settings.ocr_tessdata_path)
        self._semaphore = threading.BoundedSemaphore(1)

    def extract(
        self,
        data: bytes,
        *,
        lang_hint: Literal["auto", "my", "en"] = "auto",
    ) -> OcrResult:
        """Decode image bytes in memory, run OCR, clean Unicode and detect language."""
        from PIL import Image, UnidentifiedImageError

        from app.services.document_processing import DocumentError, check_unicode, normalize_text

        started = time.perf_counter()
        if not self._semaphore.acquire(timeout=15.0):
            raise OcrError("ocr_unavailable", "OCR is busy right now. Please try again.")
        try:
            Image.MAX_IMAGE_PIXELS = 40_000_000
            try:
                with Image.open(io.BytesIO(data)) as raw_image:
                    w, h = raw_image.size
                    if w <= 0 or h <= 0 or w * h > 40_000_000:
                        raise OcrError("bad_image", "Image dimensions are invalid or too large.")
                    raw_image.load()
                    image = raw_image.copy()
            except OcrError:
                raise
            except (UnidentifiedImageError, OSError, ValueError) as exc:
                raise OcrError("bad_image", "Could not open this image file.") from exc

            try:
                raw_text = ocr_pil_image(
                    image,
                    lang_hint=lang_hint,
                    tesseract_cmd=self.tesseract_cmd,
                    tessdata_dir=self.tessdata_dir,
                )
            except OcrError:
                raise
            except Exception as exc:
                raise OcrError("ocr_failed", "Text recognition from the image failed.") from exc
        finally:
            self._semaphore.release()

        text = normalize_text(unicodedata.normalize("NFC", raw_text))
        if sum(1 for ch in text if ch.isalnum() or is_myanmar_char(ch)) < 2:
            raise OcrError("no_text", "No readable text was found in this image.")

        try:
            check_unicode(text)
        except DocumentError as exc:
            raise OcrError("zawgyi", str(exc)) from exc

        elapsed_ms = round((time.perf_counter() - started) * 1000)
        return OcrResult(
            text=text,
            language=_detect_language(text),
            processing_ms=elapsed_ms,
        )
