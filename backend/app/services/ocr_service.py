"""
CPU-only OCR adapter service backed by Tesseract (`pytesseract`).

Security & resource controls:
- Strict language code allow-list regex (`^[a-zA-Z0-9_+]+$`) preventing CLI flag injection.
- Controlled DPI ceiling and per-page pixel ceiling before & after PyMuPDF rasterization.
- Bounded concurrency semaphore preventing unbounded Tesseract subprocesses.
- Per-page timeout enforced via pytesseract's native subprocess timeout.
- Explicit cleanup of PIL image objects and zero shell execution.
- Adapter ABC (`OCREngine`) allows swapping engines in the future without touching `doc_parser.py`.
"""
from __future__ import annotations

import io
import logging
import re
import shutil
import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from app.core.config import settings

logger = logging.getLogger(__name__)

_SAFE_LANG_RE = re.compile(r"^[a-zA-Z0-9_+]+$")
_OCR_SEMAPHORE_LOCK = threading.Lock()
_OCR_SEMAPHORE: Optional[threading.BoundedSemaphore] = None
_OCR_SEMAPHORE_SIZE: int = 0


class OCRError(Exception):
    """Base error raised during OCR processing."""


class OCRUnavailableError(OCRError):
    """Raised when pytesseract or the Tesseract binary is not installed/accessible."""


class OCRTimeoutError(OCRError):
    """Raised when OCR exceeds the configured per-page or total timeout."""


class OCRLimitExceededError(OCRError):
    """Raised when a rendered page exceeds configured DPI or pixel limits."""


@dataclass
class OCRPageResult:
    """Normalized output of OCR performed on a single page image."""

    text: str
    confidence: Optional[float] = None  # Arithmetic mean of valid word confidences in [0.0, 1.0]
    word_count: int = 0
    valid_confidence_count: int = 0
    warnings: List[str] = field(default_factory=list)


class OCREngine(ABC):
    """Abstract OCR engine interface to keep document parsing decoupled from Tesseract."""

    name: str = "unknown"

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if the OCR engine runtime and binaries are usable."""

    @abstractmethod
    def extract_image_text(
        self,
        image_bytes: bytes,
        languages: str = "eng",
        timeout_seconds: float = 15.0,
    ) -> OCRPageResult:
        """Run OCR on PNG/raster image bytes and return text with word-level confidence."""


def _get_ocr_semaphore() -> threading.BoundedSemaphore:
    """Return a lazily initialized bounded semaphore respecting OCR_MAX_CONCURRENCY."""
    global _OCR_SEMAPHORE, _OCR_SEMAPHORE_SIZE
    desired = max(1, int(settings.OCR_MAX_CONCURRENCY))
    with _OCR_SEMAPHORE_LOCK:
        if _OCR_SEMAPHORE is None or _OCR_SEMAPHORE_SIZE != desired:
            _OCR_SEMAPHORE = threading.BoundedSemaphore(desired)
            _OCR_SEMAPHORE_SIZE = desired
        return _OCR_SEMAPHORE


def validate_ocr_languages(languages: str) -> str:
    """Validate Tesseract language string strictly to prevent CLI option injection."""
    cleaned = (languages or "eng").strip()
    if not cleaned or not _SAFE_LANG_RE.match(cleaned):
        raise OCRError("Invalid OCR language configuration.")
    return cleaned


def normalize_ocr_text(text: str) -> str:
    """
    Normalize only mechanical line-ending/whitespace artifacts from OCR output.
    Never alters words, numbers, or claims.
    """
    if not text:
        return ""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [" ".join(line.split()) for line in normalized.split("\n")]
    # Collapse runs of 3+ blank lines to at most one blank line
    out_lines: List[str] = []
    blank_run = 0
    for line in lines:
        if not line:
            blank_run += 1
            if blank_run <= 1:
                out_lines.append("")
        else:
            blank_run = 0
            out_lines.append(line)
    return "\n".join(out_lines).strip()


def _reconstruct_text_and_confidence(data: Dict[str, List]) -> OCRPageResult:
    """
    Reconstruct line-ordered text and aggregate confidence from Tesseract `image_to_data`.

    Aggregate confidence formula:
    - Consider ONLY entries where stripped word text is non-empty AND `conf` parses to a finite
      number in `[0, 100]` (excludes Tesseract's sentinel `-1` for layout/empty boxes).
    - Compute the unweighted arithmetic mean of valid word confidences divided by `100.0`,
      rounded to 4 decimal places.
    - Returns `None` when no valid word confidences were produced.
    """
    texts = data.get("text") or []
    confs = data.get("conf") or []
    blocks = data.get("block_num") or []
    pars = data.get("par_num") or []
    lines = data.get("line_num") or []

    count = len(texts)
    line_buckets: Dict[Tuple[int, int, int], List[str]] = {}
    ordered_keys: List[Tuple[int, int, int]] = []
    valid_confs: List[float] = []
    word_count = 0

    for i in range(count):
        raw_word = str(texts[i] if texts[i] is not None else "").strip()
        if not raw_word:
            continue
        word_count += 1
        key = (
            int(blocks[i]) if i < len(blocks) else 0,
            int(pars[i]) if i < len(pars) else 0,
            int(lines[i]) if i < len(lines) else 0,
        )
        if key not in line_buckets:
            line_buckets[key] = []
            ordered_keys.append(key)
        line_buckets[key].append(raw_word)

        if i < len(confs):
            raw_conf = confs[i]
            try:
                conf_val = float(raw_conf)
            except (TypeError, ValueError):
                conf_val = -1.0
            if 0.0 <= conf_val <= 100.0:
                valid_confs.append(conf_val)

    reconstructed_lines = [" ".join(line_buckets[k]) for k in ordered_keys]
    final_text = normalize_ocr_text("\n".join(reconstructed_lines))

    avg_conf: Optional[float] = None
    if valid_confs:
        avg_conf = round((sum(valid_confs) / len(valid_confs)) / 100.0, 4)

    warnings: List[str] = []
    if not final_text:
        warnings.append("OCR returned empty text for page.")

    return OCRPageResult(
        text=final_text,
        confidence=avg_conf,
        word_count=word_count,
        valid_confidence_count=len(valid_confs),
        warnings=warnings,
    )


class TesseractOCREngine(OCREngine):
    """Default CPU-based OCR engine backed by pytesseract + local Tesseract binary."""

    name: str = "tesseract_ocr"

    def is_available(self) -> bool:
        try:
            import pytesseract  # noqa: F401
            from PIL import Image  # noqa: F401
        except ImportError:
            return False
        return shutil.which("tesseract") is not None

    def extract_image_text(
        self,
        image_bytes: bytes,
        languages: str = "eng",
        timeout_seconds: float = 15.0,
    ) -> OCRPageResult:
        if not image_bytes:
            raise OCRError("OCR image payload is empty.")

        safe_lang = validate_ocr_languages(languages)
        safe_timeout = max(0.5, float(timeout_seconds))

        try:
            import pytesseract
            from pytesseract import Output, TesseractNotFoundError
            from PIL import Image
        except ImportError as exc:
            raise OCRUnavailableError("OCR Python dependencies (pytesseract/Pillow) are not installed.") from exc

        if shutil.which("tesseract") is None:
            raise OCRUnavailableError("Tesseract OCR binary is not installed or not available on PATH.")

        sem = _get_ocr_semaphore()
        acquired = sem.acquire(timeout=safe_timeout)
        if not acquired:
            raise OCRTimeoutError("Timed out waiting for an available OCR worker slot.")

        try:
            with Image.open(io.BytesIO(image_bytes)) as img:
                pixel_count = img.width * img.height
                if pixel_count <= 0:
                    raise OCRError("OCR image has invalid dimensions.")
                if pixel_count > settings.OCR_MAX_PIXELS:
                    raise OCRLimitExceededError(
                        f"OCR image exceeds maximum allowed pixel count ({pixel_count} > {settings.OCR_MAX_PIXELS})."
                    )
                # Convert to grayscale for cleaner, lower-memory OCR on CPU
                gray = img.convert("L")
                try:
                    data = pytesseract.image_to_data(
                        gray,
                        lang=safe_lang,
                        output_type=Output.DICT,
                        timeout=safe_timeout,
                        config="--oem 3 --psm 3",
                    )
                finally:
                    gray.close()
            return _reconstruct_text_and_confidence(data)
        except (OCRUnavailableError, OCRTimeoutError, OCRLimitExceededError, OCRError):
            raise
        except TesseractNotFoundError as exc:
            raise OCRUnavailableError("Tesseract OCR binary could not be executed.") from exc
        except RuntimeError as exc:
            err_msg = str(exc).lower()
            if "timeout" in err_msg:
                raise OCRTimeoutError("Tesseract OCR timed out while processing page.") from exc
            logger.warning("Tesseract runtime failure: %s", type(exc).__name__)
            raise OCRError(f"OCR processing failed: {type(exc).__name__}") from exc
        except Exception as exc:
            logger.warning("Unexpected OCR failure: %s", type(exc).__name__)
            raise OCRError(f"OCR processing failed: {type(exc).__name__}") from exc
        finally:
            sem.release()


_DEFAULT_OCR_ENGINE = TesseractOCREngine()


def get_default_ocr_engine() -> OCREngine:
    """Return the configured default OCR engine adapter."""
    return _DEFAULT_OCR_ENGINE


def rasterize_pdf_page_safe(
    page,
    dpi: Optional[int] = None,
    max_dpi: Optional[int] = None,
    max_pixels: Optional[int] = None,
) -> Tuple[bytes, int, int]:
    """
    Rasterize a single PyMuPDF page to PNG bytes while enforcing DPI and pixel ceilings.
    Raises OCRLimitExceededError BEFORE allocating an oversized pixmap.
    """
    import fitz

    effective_max_dpi = max(72, int(max_dpi if max_dpi is not None else settings.OCR_MAX_DPI))
    effective_dpi = max(72, min(int(dpi if dpi is not None else settings.OCR_DPI), effective_max_dpi))
    pixel_limit = max(1, int(max_pixels if max_pixels is not None else settings.OCR_MAX_PIXELS))

    rect = page.rect
    zoom = effective_dpi / 72.0
    est_width = max(1, int(round(rect.width * zoom)))
    est_height = max(1, int(round(rect.height * zoom)))
    est_pixels = est_width * est_height

    if est_pixels > pixel_limit:
        raise OCRLimitExceededError(
            f"Rendered page exceeds maximum allowed pixel count ({est_pixels} > {pixel_limit} at {effective_dpi} DPI)."
        )

    matrix = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=matrix, colorspace=fitz.csGRAY, alpha=False)
    try:
        actual_pixels = pix.width * pix.height
        if actual_pixels > pixel_limit:
            raise OCRLimitExceededError(
                f"Rendered page exceeds maximum allowed pixel count ({actual_pixels} > {pixel_limit})."
            )
        return pix.tobytes("png"), pix.width, pix.height
    finally:
        # Release PyMuPDF pixmap memory promptly
        del pix
