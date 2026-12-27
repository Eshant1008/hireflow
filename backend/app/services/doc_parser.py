"""
LLM-free document validation, extraction, page provenance, and OCR orchestration.

Canonical offset convention:
- `page_number` is 1-based for PDF pages and `None` for non-paginated formats (DOCX, TXT).
- `document_char_start` is 0-based (inclusive) into `ParsedDocument.full_text`.
- `document_char_end` is 0-based (exclusive) into `ParsedDocument.full_text`.
- Non-empty page texts are joined using the deterministic separator `PAGE_SEPARATOR = "\\n\\n"`.
- For every non-empty page (before any max-char truncation):
      full_text[page.document_char_start:page.document_char_end] == page.text
- Empty/skipped pages keep `document_char_start == document_char_end` at the current cursor
  and do not emit extra separators.
"""
from __future__ import annotations

import io
import logging
import os
import time
import zipfile
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import docx
import fitz  # PyMuPDF

from app.core.config import settings
from app.services.ocr_service import (
    OCREngine,
    OCRError,
    OCRLimitExceededError,
    OCRTimeoutError,
    OCRUnavailableError,
    get_default_ocr_engine,
    normalize_ocr_text,
    rasterize_pdf_page_safe,
)

logger = logging.getLogger(__name__)

EXTRACTOR_VERSION = "hireflow-doc-parser/1.1.0"
PAGE_SEPARATOR = "\n\n"
MAX_EXTRACTED_TEXT_CHARS = 250_000
MAX_PDF_PAGES = 40

ALLOWED_MIME_BY_EXT = {
    ".pdf": {"application/pdf", "application/x-pdf", "application/octet-stream", ""},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
        "application/octet-stream",
        "",
    },
    ".txt": {"text/plain", "application/octet-stream", ""},
}


class DocumentParsingError(Exception):
    """Custom exception raised when document validation or parsing fails."""


@dataclass
class ParsedPage:
    """Page-level (or whole-document for non-paginated formats) extraction segment with canonical offsets."""

    page_number: Optional[int]
    text: str
    extraction_method: str
    ocr_confidence: Optional[float] = None
    document_char_start: int = 0
    document_char_end: int = 0


@dataclass
class ParsedDocument:
    """Structured LLM-free document extraction output with provenance and review flags."""

    full_text: str
    pages: List[ParsedPage]
    extraction_method: str
    ocr_confidence: Optional[float] = None
    needs_manual_review: bool = False
    page_count: Optional[int] = None
    extractor_version: str = EXTRACTOR_VERSION
    warnings: List[str] = field(default_factory=list)


def validate_upload_file(filename: str, content: bytes, content_type: str | None = None) -> str:
    """
    Validate file extension, size, MIME type, and magic-byte signature.
    Returns normalized lowercase extension (e.g. '.pdf').
    """
    if not filename:
        raise DocumentParsingError("File name is missing.")
    if not content:
        raise DocumentParsingError("Uploaded file is empty.")
    if len(content) > settings.MAX_UPLOAD_SIZE_BYTES:
        max_mb = settings.MAX_UPLOAD_SIZE_BYTES // (1024 * 1024)
        raise DocumentParsingError(f"File exceeds maximum allowed size of {max_mb} MB.")

    _, ext = os.path.splitext(filename.lower())
    allowed_exts = [e.lower() for e in settings.ALLOWED_UPLOAD_EXTENSIONS]
    if ext not in allowed_exts:
        raise DocumentParsingError(
            f"Unsupported file type '{ext or 'unknown'}'. Supported formats: {', '.join(allowed_exts)}."
        )

    mime = (content_type or "").split(";")[0].strip().lower()
    if ext in ALLOWED_MIME_BY_EXT and mime not in ALLOWED_MIME_BY_EXT[ext]:
        raise DocumentParsingError(f"Invalid MIME type '{mime}' for file extension '{ext}'.")

    # Signature verification
    if ext == ".pdf" and not content.lstrip()[:5].startswith(b"%PDF-"):
        raise DocumentParsingError("File does not have a valid PDF signature.")
    if ext == ".docx":
        if not content.startswith(b"PK\x03\x04"):
            raise DocumentParsingError("File does not have a valid DOCX (ZIP) signature.")
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                names = set(zf.namelist())
                if "word/document.xml" not in names:
                    raise DocumentParsingError("DOCX archive is missing word/document.xml.")
                # Guard against zip bombs
                total_uncompressed = sum(info.file_size for info in zf.infolist())
                if total_uncompressed > 50 * 1024 * 1024:
                    raise DocumentParsingError("DOCX archive expands beyond safe size limit.")
        except zipfile.BadZipFile as exc:
            raise DocumentParsingError("Corrupted DOCX archive.") from exc
    if ext == ".txt":
        if b"\x00" in content[:4096]:
            raise DocumentParsingError("TXT file appears to contain binary data.")

    return ext


def _count_meaningful_chars(text: str) -> int:
    """Count alphanumeric characters to distinguish real text from stray punctuation/whitespace."""
    return sum(1 for ch in text if ch.isalnum())


def _compute_image_coverage(page: fitz.Page) -> Tuple[bool, float]:
    """
    Estimate whether a PDF page contains embedded raster images and what fraction
    of the page area they cover (clamped to [0.0, 1.0]).
    """
    rect = page.rect
    page_area = float(rect.width * rect.height)
    if page_area <= 0:
        return False, 0.0

    has_images = False
    covered_area = 0.0

    try:
        image_infos = page.get_image_info()
    except Exception:
        image_infos = []

    if image_infos:
        has_images = True
        for info in image_infos:
            bbox_raw = info.get("bbox")
            if not bbox_raw or len(bbox_raw) != 4:
                continue
            clipped = fitz.Rect(bbox_raw) & rect
            if not clipped.is_empty and clipped.width > 0 and clipped.height > 0:
                covered_area += float(clipped.width * clipped.height)
    else:
        try:
            imgs = page.get_images(full=False)
            has_images = bool(imgs)
        except Exception:
            has_images = False

    return has_images, min(1.0, covered_area / page_area)


def _should_ocr_pdf_page(native_text: str, has_images: bool, image_coverage: float) -> Tuple[bool, str]:
    """
    Conservative page-level OCR trigger combining native character count and image coverage:
    - Pages with >= OCR_MIN_NATIVE_CHARS alphanumeric chars use native text (no OCR).
    - Pages with zero text and no images are treated as blank (no OCR).
    - Pages with embedded images covering >= OCR_MIN_IMAGE_COVERAGE (or any image when native
      alphanumeric chars < 15) trigger OCR.
    - Sparse text-only pages keep native text without invoking OCR.
    """
    meaningful = _count_meaningful_chars(native_text)
    if meaningful >= settings.OCR_MIN_NATIVE_CHARS:
        return False, "native_sufficient"

    if not has_images:
        if meaningful == 0:
            return False, "blank_page"
        return False, "sparse_native_no_images"

    if image_coverage >= settings.OCR_MIN_IMAGE_COVERAGE or meaningful < 15:
        return True, "low_native_with_image"

    return False, "low_image_coverage"


def _assemble_canonical_text(pages: List[ParsedPage], max_chars: int = MAX_EXTRACTED_TEXT_CHARS) -> Tuple[str, bool]:
    """
    Join non-empty page texts with `PAGE_SEPARATOR` and populate exact zero-based
    exclusive `[document_char_start, document_char_end)` offsets on every `ParsedPage`.
    Returns `(full_text, was_truncated)`.
    """
    parts: List[str] = []
    cursor = 0

    for page in pages:
        seg_text = page.text
        if not seg_text:
            page.document_char_start = cursor
            page.document_char_end = cursor
            continue

        if parts:
            parts.append(PAGE_SEPARATOR)
            cursor += len(PAGE_SEPARATOR)

        start = cursor
        end = start + len(seg_text)
        page.document_char_start = start
        page.document_char_end = end
        parts.append(seg_text)
        cursor = end

    full_text = "".join(parts)
    if len(full_text) <= max_chars:
        return full_text, False

    truncated = full_text[:max_chars]
    for page in pages:
        if page.document_char_start >= max_chars:
            page.document_char_start = max_chars
            page.document_char_end = max_chars
            page.text = ""
        elif page.document_char_end > max_chars:
            keep = max_chars - page.document_char_start
            page.document_char_end = max_chars
            page.text = page.text[:keep]

    return truncated, True


def _aggregate_ocr_confidence(pages: List[ParsedPage]) -> Optional[float]:
    """
    Compute document-level OCR confidence as the arithmetic mean of page-level
    OCR confidences across pages that actually ran OCR and produced valid confidence.
    """
    vals = [
        p.ocr_confidence
        for p in pages
        if p.extraction_method == "tesseract_ocr" and p.ocr_confidence is not None
    ]
    if not vals:
        return None
    return round(sum(vals) / len(vals), 4)


def parse_pdf_document(content: bytes, ocr_engine: Optional[OCREngine] = None) -> ParsedDocument:
    """
    Extract structured text and page-level provenance from a PDF using PyMuPDF first,
    falling back conservatively to CPU-based OCR only for pages that appear scanned.
    Never raises on recoverable per-page OCR failures — records warnings and sets
    `needs_manual_review = True`.
    """
    if not content:
        raise DocumentParsingError("PDF file is empty")

    engine = ocr_engine or get_default_ocr_engine()
    warnings: List[str] = []
    needs_manual_review = False
    ocr_start_monotonic = time.monotonic()
    total_timeout = max(1.0, float(settings.OCR_TOTAL_TIMEOUT_SECONDS))

    try:
        doc = fitz.open(stream=content, filetype="pdf")
    except Exception as exc:
        raise DocumentParsingError(f"Failed to parse PDF document: {type(exc).__name__}") from exc

    pages: List[ParsedPage] = []
    try:
        page_count = len(doc)
        if page_count > MAX_PDF_PAGES:
            raise DocumentParsingError(f"PDF exceeds maximum supported page count ({MAX_PDF_PAGES}).")

        used_native = False
        used_ocr = False

        for idx in range(page_count):
            page_num = idx + 1
            try:
                page = doc[idx]
                native_raw = page.get_text("text") or ""
                native_text = normalize_ocr_text(native_raw)
                has_images, image_coverage = _compute_image_coverage(page)
            except Exception as exc:
                needs_manual_review = True
                warnings.append(f"Page {page_num}: corrupted or unreadable PDF page ({type(exc).__name__}).")
                pages.append(
                    ParsedPage(
                        page_number=page_num,
                        text="",
                        extraction_method="page_error",
                        ocr_confidence=None,
                    )
                )
                continue

            should_ocr, reason = _should_ocr_pdf_page(native_text, has_images, image_coverage)

            if not should_ocr:
                if reason == "blank_page":
                    pages.append(
                        ParsedPage(
                            page_number=page_num,
                            text="",
                            extraction_method="skipped_blank",
                            ocr_confidence=None,
                        )
                    )
                else:
                    if native_text:
                        used_native = True
                    pages.append(
                        ParsedPage(
                            page_number=page_num,
                            text=native_text,
                            extraction_method="pymupdf_native",
                            ocr_confidence=None,
                        )
                    )
                continue

            # Page requires OCR fallback
            if not settings.OCR_ENABLED:
                needs_manual_review = True
                warnings.append(f"Page {page_num}: appears scanned, but OCR is disabled.")
                pages.append(
                    ParsedPage(
                        page_number=page_num,
                        text=native_text,
                        extraction_method="ocr_disabled",
                        ocr_confidence=None,
                    )
                )
                continue

            elapsed = time.monotonic() - ocr_start_monotonic
            remaining_total = total_timeout - elapsed
            if remaining_total <= 0.5:
                needs_manual_review = True
                warnings.append(f"Page {page_num}: skipped because total document OCR timeout was reached.")
                pages.append(
                    ParsedPage(
                        page_number=page_num,
                        text=native_text,
                        extraction_method="ocr_timeout",
                        ocr_confidence=None,
                    )
                )
                continue

            page_timeout = min(float(settings.OCR_PAGE_TIMEOUT_SECONDS), remaining_total)

            try:
                png_bytes, _w, _h = rasterize_pdf_page_safe(page)
                ocr_res = engine.extract_image_text(
                    png_bytes,
                    languages=settings.OCR_LANGUAGES,
                    timeout_seconds=page_timeout,
                )
                used_ocr = True
                chosen_text = ocr_res.text or native_text

                if not ocr_res.text:
                    needs_manual_review = True
                    warnings.append(f"Page {page_num}: OCR returned empty text.")
                elif (
                    ocr_res.confidence is not None
                    and ocr_res.confidence < settings.OCR_REVIEW_CONFIDENCE_THRESHOLD
                ):
                    needs_manual_review = True
                    warnings.append(
                        f"Page {page_num}: OCR confidence ({ocr_res.confidence:.2f}) is below "
                        f"manual-review threshold ({settings.OCR_REVIEW_CONFIDENCE_THRESHOLD:.2f})."
                    )
                elif ocr_res.confidence is None and ocr_res.text:
                    needs_manual_review = True
                    warnings.append(f"Page {page_num}: OCR did not return valid confidence metadata.")

                pages.append(
                    ParsedPage(
                        page_number=page_num,
                        text=chosen_text,
                        extraction_method=engine.name,
                        ocr_confidence=ocr_res.confidence,
                    )
                )
            except OCRUnavailableError:
                needs_manual_review = True
                warnings.append(f"Page {page_num}: OCR engine is unavailable; manual review required.")
                pages.append(
                    ParsedPage(
                        page_number=page_num,
                        text=native_text,
                        extraction_method="ocr_unavailable",
                        ocr_confidence=None,
                    )
                )
            except OCRTimeoutError:
                needs_manual_review = True
                warnings.append(f"Page {page_num}: OCR timed out; manual review required.")
                pages.append(
                    ParsedPage(
                        page_number=page_num,
                        text=native_text,
                        extraction_method="ocr_timeout",
                        ocr_confidence=None,
                    )
                )
            except OCRLimitExceededError as exc:
                needs_manual_review = True
                warnings.append(f"Page {page_num}: {exc}")
                pages.append(
                    ParsedPage(
                        page_number=page_num,
                        text=native_text,
                        extraction_method="ocr_limit_exceeded",
                        ocr_confidence=None,
                    )
                )
            except OCRError as exc:
                needs_manual_review = True
                warnings.append(f"Page {page_num}: OCR failed ({type(exc).__name__}); manual review required.")
                pages.append(
                    ParsedPage(
                        page_number=page_num,
                        text=native_text,
                        extraction_method="ocr_failed",
                        ocr_confidence=None,
                    )
                )
    finally:
        doc.close()

    full_text, was_truncated = _assemble_canonical_text(pages, MAX_EXTRACTED_TEXT_CHARS)
    if was_truncated:
        needs_manual_review = True
        warnings.append(f"Extracted text exceeded {MAX_EXTRACTED_TEXT_CHARS:,} characters and was truncated.")

    if not full_text.strip():
        needs_manual_review = True
        if not any("OCR" in w or "corrupted" in w for w in warnings):
            warnings.append("No readable text extracted from PDF.")

    # Detect suspicious extraction gaps on multi-page documents (e.g., content page yielded empty text)
    if page_count > 1:
        failed_pages = [
            p.page_number
            for p in pages
            if p.extraction_method in {"page_error", "ocr_failed", "ocr_timeout", "ocr_unavailable", "ocr_limit_exceeded", "ocr_disabled"}
        ]
        if failed_pages:
            needs_manual_review = True

    if used_native and used_ocr:
        doc_method = "mixed_pdf_ocr"
    elif used_ocr:
        doc_method = engine.name
    elif used_native:
        doc_method = "pymupdf_native"
    else:
        failure_methods = {
            p.extraction_method
            for p in pages
            if p.extraction_method
            in {"page_error", "ocr_failed", "ocr_timeout", "ocr_unavailable", "ocr_limit_exceeded", "ocr_disabled"}
        }
        if len(failure_methods) == 1:
            doc_method = next(iter(failure_methods))
        elif failure_methods:
            doc_method = "ocr_failed"
        else:
            doc_method = "pymupdf_native"

    return ParsedDocument(
        full_text=full_text,
        pages=pages,
        extraction_method=doc_method,
        ocr_confidence=_aggregate_ocr_confidence(pages),
        needs_manual_review=needs_manual_review,
        page_count=page_count,
        extractor_version=EXTRACTOR_VERSION,
        warnings=warnings,
    )


def parse_docx_document(content: bytes) -> ParsedDocument:
    """Extract clean text (paragraphs + table cells) from a DOCX file without fabricating PDF pages."""
    if not content:
        raise DocumentParsingError("DOCX file is empty")
    try:
        file_stream = io.BytesIO(content)
        doc = docx.Document(file_stream)
        text_parts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    text_parts.append(row_text)
        full_text = normalize_ocr_text("\n".join(text_parts))
        if not full_text:
            raise DocumentParsingError("No readable text found in DOCX")

        warnings: List[str] = []
        needs_manual_review = False
        if len(full_text) > MAX_EXTRACTED_TEXT_CHARS:
            full_text = full_text[:MAX_EXTRACTED_TEXT_CHARS]
            needs_manual_review = True
            warnings.append(f"Extracted text exceeded {MAX_EXTRACTED_TEXT_CHARS:,} characters and was truncated.")

        page = ParsedPage(
            page_number=None,  # Do NOT fabricate PDF page numbers for DOCX
            text=full_text,
            extraction_method="docx_xml",
            ocr_confidence=None,
            document_char_start=0,
            document_char_end=len(full_text),
        )
        return ParsedDocument(
            full_text=full_text,
            pages=[page],
            extraction_method="docx_xml",
            ocr_confidence=None,
            needs_manual_review=needs_manual_review,
            page_count=None,
            extractor_version=EXTRACTOR_VERSION,
            warnings=warnings,
        )
    except DocumentParsingError:
        raise
    except Exception as exc:
        raise DocumentParsingError(f"Failed to parse DOCX document: {type(exc).__name__}") from exc


def parse_txt_document(content: bytes) -> ParsedDocument:
    """Extract UTF-8 text from a TXT file without fabricating PDF page numbers."""
    text = normalize_ocr_text(content.decode("utf-8", errors="replace"))
    if not text:
        raise DocumentParsingError("No readable text found in TXT file.")

    warnings: List[str] = []
    needs_manual_review = False
    if len(text) > MAX_EXTRACTED_TEXT_CHARS:
        text = text[:MAX_EXTRACTED_TEXT_CHARS]
        needs_manual_review = True
        warnings.append(f"Extracted text exceeded {MAX_EXTRACTED_TEXT_CHARS:,} characters and was truncated.")

    page = ParsedPage(
        page_number=None,  # Do NOT fabricate PDF page numbers for TXT
        text=text,
        extraction_method="txt_utf8",
        ocr_confidence=None,
        document_char_start=0,
        document_char_end=len(text),
    )
    return ParsedDocument(
        full_text=text,
        pages=[page],
        extraction_method="txt_utf8",
        ocr_confidence=None,
        needs_manual_review=needs_manual_review,
        page_count=None,
        extractor_version=EXTRACTOR_VERSION,
        warnings=warnings,
    )


def parse_document_bytes(
    filename: str,
    content: bytes,
    content_type: str | None = None,
    ocr_engine: Optional[OCREngine] = None,
) -> ParsedDocument:
    """Validate and extract a structured `ParsedDocument` from `.pdf`, `.docx`, or `.txt`."""
    ext = validate_upload_file(filename, content, content_type)
    if ext == ".pdf":
        return parse_pdf_document(content, ocr_engine=ocr_engine)
    if ext == ".docx":
        return parse_docx_document(content)
    if ext == ".txt":
        return parse_txt_document(content)
    raise DocumentParsingError(f"Unsupported file type: {ext}. Please upload a PDF, DOCX, or TXT file.")


# ── Backwards-compatible string-returning API ─────────────────────────────────

def parse_pdf_bytes(content: bytes, ocr_engine: Optional[OCREngine] = None) -> str:
    """Extract text from a PDF file using PyMuPDF (+ OCR fallback when needed)."""
    parsed = parse_pdf_document(content, ocr_engine=ocr_engine)
    if not parsed.full_text.strip():
        detail = "; ".join(parsed.warnings) if parsed.warnings else "No readable text found in PDF."
        raise DocumentParsingError(detail)
    return parsed.full_text


def parse_docx_bytes(content: bytes) -> str:
    """Extract clean text (paragraphs + table cells) from a DOCX file using python-docx."""
    return parse_docx_document(content).full_text


def extract_text_from_file(
    filename: str,
    content: bytes,
    content_type: str | None = None,
    ocr_engine: Optional[OCREngine] = None,
) -> str:
    """Validate and extract clean text from supported document types (.pdf, .docx, .txt)."""
    parsed = parse_document_bytes(filename, content, content_type, ocr_engine=ocr_engine)
    if not parsed.full_text.strip():
        detail = "; ".join(parsed.warnings) if parsed.warnings else "No readable text found in document."
        raise DocumentParsingError(detail)
    return parsed.full_text
