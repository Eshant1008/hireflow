"""
Comprehensive tests for LLM-free document extraction, page/character provenance,
Tesseract OCR integration, failure/security controls, and upload metadata persistence.

All test documents are 100% synthetic (no real candidate resumes).
"""
from __future__ import annotations

import io
import os
import tempfile
import fitz
import pytest
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select

from app.core.config import settings
from app.models.job import Job
from app.models.candidate import Candidate, CandidateDocument
from app.services.doc_parser import (
    DocumentParsingError,
    MAX_EXTRACTED_TEXT_CHARS,
    MAX_PDF_PAGES,
    PAGE_SEPARATOR,
    parse_document_bytes,
    parse_pdf_bytes,
    parse_pdf_document,
)
from app.services.ocr_service import (
    OCREngine,
    OCRError,
    OCRLimitExceededError,
    OCRPageResult,
    OCRTimeoutError,
    OCRUnavailableError,
    TesseractOCREngine,
    _reconstruct_text_and_confidence,
    rasterize_pdf_page_safe,
    validate_ocr_languages,
)


def _render_text_image_png(lines: list[str], width: int = 1200, height: int = 500) -> bytes:
    """Create a crisp high-contrast synthetic PNG image containing known readable text."""
    img = Image.new("RGB", (width, height), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    font = None
    for candidate in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:\\Windows\\Fonts\\arial.ttf",
        "C:\\Windows\\Fonts\\calibri.ttf",
    ):
        if os.path.exists(candidate):
            try:
                font = ImageFont.truetype(candidate, 40)
                break
            except Exception:
                pass
    if font is None:
        font = ImageFont.load_default()

    y = 70
    for line in lines:
        draw.text((60, y), line, fill=(0, 0, 0), font=font)
        y += 80

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_scanned_pdf(lines: list[str]) -> bytes:
    png_bytes = _render_text_image_png(lines)
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    page.insert_image(fitz.Rect(36, 36, 576, 500), stream=png_bytes)
    pdf_bytes = doc.write()
    doc.close()
    return pdf_bytes


def _make_mixed_pdf(page1_native: str, page2_lines: list[str], page3_native: str) -> bytes:
    png_bytes = _render_text_image_png(page2_lines)
    doc = fitz.open()

    p1 = doc.new_page(width=612, height=792)
    p1.insert_text((50, 72), page1_native, fontsize=12)

    p2 = doc.new_page(width=612, height=792)
    p2.insert_image(fitz.Rect(36, 36, 576, 500), stream=png_bytes)

    p3 = doc.new_page(width=612, height=792)
    p3.insert_text((50, 72), page3_native, fontsize=12)

    pdf_bytes = doc.write()
    doc.close()
    return pdf_bytes


class StubOCREngine(OCREngine):
    name = "tesseract_ocr"

    def __init__(self, handler=None, result: OCRPageResult | None = None):
        self.calls = 0
        self.handler = handler
        self.result = result or OCRPageResult(text="Stub OCR text", confidence=0.92, word_count=3, valid_confidence_count=3)

    def is_available(self) -> bool:
        return True

    def extract_image_text(self, image_bytes: bytes, languages: str = "eng", timeout_seconds: float = 15.0) -> OCRPageResult:
        self.calls += 1
        if self.handler is not None:
            return self.handler(image_bytes, languages, timeout_seconds)
        return self.result


# ── A. Native PDF & Provenance Offsets ───────────────────────────────────────

def test_native_pdf_preserves_text_offsets_and_skips_ocr():
    doc = fitz.open()
    p1 = doc.new_page()
    p1.insert_text((50, 60), "Page One: Senior Python Engineer with FastAPI and SQLAlchemy experience.")
    p2 = doc.new_page()
    p2.insert_text((50, 60), "Page Two: Built PostgreSQL pipelines and Docker deployment automation.")
    pdf_bytes = doc.write()
    doc.close()

    stub = StubOCREngine()
    parsed = parse_pdf_document(pdf_bytes, ocr_engine=stub)

    assert stub.calls == 0  # Native PDF MUST NOT invoke OCR
    assert parsed.extraction_method == "pymupdf_native"
    assert parsed.page_count == 2
    assert parsed.ocr_confidence is None
    assert parsed.needs_manual_review is False
    assert [p.page_number for p in parsed.pages] == [1, 2]
    assert parsed.full_text == PAGE_SEPARATOR.join(p.text for p in parsed.pages)

    # Exact canonical offset invariant
    for page in parsed.pages:
        assert parsed.full_text[page.document_char_start : page.document_char_end] == page.text


def test_blank_pdf_page_does_not_invoke_ocr():
    doc = fitz.open()
    p1 = doc.new_page()
    p1.insert_text((50, 60), "First page contains substantial native text describing Python backend services.")
    doc.new_page()  # Completely blank second page
    pdf_bytes = doc.write()
    doc.close()

    stub = StubOCREngine()
    parsed = parse_pdf_document(pdf_bytes, ocr_engine=stub)
    assert stub.calls == 0
    assert parsed.page_count == 2
    assert parsed.pages[0].extraction_method == "pymupdf_native"
    assert parsed.pages[1].extraction_method == "skipped_blank"
    assert parsed.pages[1].text == ""
    assert parsed.pages[1].document_char_start == parsed.pages[1].document_char_end


# ── B. Scanned PDF (real Tesseract when installed) ───────────────────────────

def test_scanned_pdf_real_tesseract_ocr():
    engine = TesseractOCREngine()
    if not engine.is_available():
        pytest.skip("Tesseract OCR binary is not installed in this host environment (verified inside Docker image).")

    pdf_bytes = _make_scanned_pdf([
        "SYNTHETIC RESUME",
        "Python Backend Engineer",
        "PostgreSQL Docker FastAPI",
    ])
    parsed = parse_pdf_document(pdf_bytes, ocr_engine=engine)
    assert parsed.extraction_method == "tesseract_ocr"
    assert parsed.page_count == 1
    assert parsed.pages[0].page_number == 1
    assert parsed.pages[0].extraction_method == "tesseract_ocr"
    assert parsed.ocr_confidence is not None
    assert 0.0 <= parsed.ocr_confidence <= 1.0
    low = parsed.full_text.lower()
    assert "python" in low
    assert "postgresql" in low or "postgres" in low
    assert parsed.full_text[parsed.pages[0].document_char_start : parsed.pages[0].document_char_end] == parsed.pages[0].text


# ── C. Mixed PDF (Native + Scanned + Native) ─────────────────────────────────

def test_mixed_pdf_page_specific_methods_and_offsets_stub():
    pdf_bytes = _make_mixed_pdf(
        page1_native="Page One Native: Candidate Summary with 6 years building Python APIs.",
        page2_lines=["SCANNED PAGE", "Kubernetes Helm Terraform"],
        page3_native="Page Three Native: Education Bachelor of Technology in Computer Science.",
    )
    stub = StubOCREngine(
        result=OCRPageResult(
            text="SCANNED PAGE\nKubernetes Helm Terraform",
            confidence=0.89,
            word_count=5,
            valid_confidence_count=5,
        )
    )
    parsed = parse_pdf_document(pdf_bytes, ocr_engine=stub)

    assert stub.calls == 1  # ONLY page 2 triggers OCR
    assert parsed.extraction_method == "mixed_pdf_ocr"
    assert parsed.page_count == 3
    assert parsed.ocr_confidence == 0.89
    assert [p.extraction_method for p in parsed.pages] == [
        "pymupdf_native",
        "tesseract_ocr",
        "pymupdf_native",
    ]
    assert [p.page_number for p in parsed.pages] == [1, 2, 3]
    for p in parsed.pages:
        assert parsed.full_text[p.document_char_start : p.document_char_end] == p.text
    assert "Kubernetes" in parsed.full_text


def test_mixed_pdf_real_tesseract_ocr():
    engine = TesseractOCREngine()
    if not engine.is_available():
        pytest.skip("Tesseract OCR binary is not installed in this host environment (verified inside Docker image).")

    pdf_bytes = _make_mixed_pdf(
        page1_native="Page One Native: Candidate Summary with 6 years building Python APIs.",
        page2_lines=["SCANNED EXPERIENCE", "Kubernetes Terraform AWS"],
        page3_native="Page Three Native: Education Bachelor of Science in Computer Science.",
    )
    parsed = parse_pdf_document(pdf_bytes, ocr_engine=engine)
    assert parsed.extraction_method == "mixed_pdf_ocr"
    assert [p.extraction_method for p in parsed.pages] == [
        "pymupdf_native",
        "tesseract_ocr",
        "pymupdf_native",
    ]
    assert "kubernetes" in parsed.full_text.lower()
    for p in parsed.pages:
        assert parsed.full_text[p.document_char_start : p.document_char_end] == p.text


# ── E. Failure, Confidence & Security Controls ───────────────────────────────

def test_ocr_timeout_flags_manual_review():
    def _timeout(_img, _lang, _to):
        raise OCRTimeoutError("Tesseract timed out.")

    pdf_bytes = _make_scanned_pdf(["TIMEOUT TEST"])
    parsed = parse_pdf_document(pdf_bytes, ocr_engine=StubOCREngine(handler=_timeout))
    assert parsed.needs_manual_review is True
    assert parsed.extraction_method == "ocr_timeout"
    assert parsed.pages[0].extraction_method == "ocr_timeout"
    assert any("timed out" in w.lower() for w in parsed.warnings)


def test_ocr_unavailable_flags_manual_review_and_legacy_raises():
    def _unavail(_img, _lang, _to):
        raise OCRUnavailableError("Tesseract missing.")

    pdf_bytes = _make_scanned_pdf(["UNAVAILABLE TEST"])
    parsed = parse_pdf_document(pdf_bytes, ocr_engine=StubOCREngine(handler=_unavail))
    assert parsed.needs_manual_review is True
    assert parsed.extraction_method == "ocr_unavailable"
    assert any("unavailable" in w.lower() for w in parsed.warnings)

    # Backwards-compatible string wrapper still raises DocumentParsingError on empty extraction
    with pytest.raises(DocumentParsingError):
        parse_pdf_bytes(pdf_bytes, ocr_engine=StubOCREngine(handler=_unavail))


def test_invalid_pdf_raises():
    with pytest.raises(DocumentParsingError):
        parse_pdf_document(b"%PDF-corrupted-garbage-not-a-pdf")


def test_corrupted_page_preserves_other_pages(monkeypatch):
    doc = fitz.open()
    p1 = doc.new_page()
    p1.insert_text((50, 60), "Valid page one text describing FastAPI and PostgreSQL systems.")
    p2 = doc.new_page()
    p2.insert_text((50, 60), "Valid page two text describing Docker deployment pipelines.")
    pdf_bytes = doc.write()
    doc.close()

    orig_get_text = fitz.Page.get_text

    def _boom_on_page_2(self, *args, **kwargs):
        if self.number == 1:
            raise RuntimeError("simulated corrupt content stream")
        return orig_get_text(self, *args, **kwargs)

    monkeypatch.setattr(fitz.Page, "get_text", _boom_on_page_2)
    parsed = parse_pdf_document(pdf_bytes, ocr_engine=StubOCREngine())
    assert parsed.needs_manual_review is True
    assert parsed.pages[0].extraction_method == "pymupdf_native"
    assert parsed.pages[1].extraction_method == "page_error"
    assert any("corrupted" in w.lower() for w in parsed.warnings)


def test_oversized_rendered_page_rejected_before_pixmap(monkeypatch):
    monkeypatch.setattr(settings, "OCR_MAX_PIXELS", 1_000_000)
    doc = fitz.open()
    page = doc.new_page(width=2000, height=2000)  # At 200 DPI -> ~5556x5556 = 30.8M px
    try:
        with pytest.raises(OCRLimitExceededError):
            rasterize_pdf_page_safe(page, dpi=200, max_dpi=300, max_pixels=1_000_000)
    finally:
        doc.close()


def test_excessive_page_count_rejected():
    doc = fitz.open()
    for _ in range(MAX_PDF_PAGES + 1):
        doc.new_page()
    pdf_bytes = doc.write()
    doc.close()
    with pytest.raises(DocumentParsingError) as exc:
        parse_pdf_document(pdf_bytes, ocr_engine=StubOCREngine())
    assert str(MAX_PDF_PAGES) in str(exc.value)


def test_low_confidence_and_empty_ocr_trigger_manual_review():
    pdf_bytes = _make_scanned_pdf(["BLURRY TEXT"])

    low_stub = StubOCREngine(
        result=OCRPageResult(text="Blurry text extracted", confidence=0.42, word_count=3, valid_confidence_count=3)
    )
    parsed_low = parse_pdf_document(pdf_bytes, ocr_engine=low_stub)
    assert parsed_low.needs_manual_review is True
    assert parsed_low.ocr_confidence == 0.42
    assert any("below" in w.lower() for w in parsed_low.warnings)

    empty_stub = StubOCREngine(
        result=OCRPageResult(text="", confidence=None, word_count=0, valid_confidence_count=0)
    )
    parsed_empty = parse_pdf_document(pdf_bytes, ocr_engine=empty_stub)
    assert parsed_empty.needs_manual_review is True
    assert any("empty" in w.lower() for w in parsed_empty.warnings)


def test_total_ocr_timeout_skips_remaining_pages(monkeypatch):
    monkeypatch.setattr(settings, "OCR_TOTAL_TIMEOUT_SECONDS", 1.0)
    png_bytes = _render_text_image_png(["SLOW PAGE"])
    doc = fitz.open()
    for _ in range(2):
        p = doc.new_page(width=612, height=792)
        p.insert_image(fitz.Rect(36, 36, 576, 500), stream=png_bytes)
    pdf_bytes = doc.write()
    doc.close()

    import time

    def _slow(_img, _lang, _to):
        time.sleep(0.7)
        return OCRPageResult(text="Page text", confidence=0.9, word_count=2, valid_confidence_count=2)

    parsed = parse_pdf_document(pdf_bytes, ocr_engine=StubOCREngine(handler=_slow))
    assert parsed.needs_manual_review is True
    assert parsed.pages[0].extraction_method == "tesseract_ocr"
    assert parsed.pages[1].extraction_method == "ocr_timeout"


def test_language_validation_blocks_injection():
    assert validate_ocr_languages("eng") == "eng"
    assert validate_ocr_languages("eng+fra") == "eng+fra"
    for bad in ("eng; rm -rf /", "--psm 6", "eng fra", "../eng"):
        with pytest.raises(OCRError):
            validate_ocr_languages(bad)


def test_confidence_aggregation_excludes_invalid_values():
    data = {
        "text": ["", "Python", "FastAPI", "Noise", ""],
        "conf": ["-1", "90", "80", "not-a-num", "-1"],
        "block_num": [1, 1, 1, 1, 1],
        "par_num": [1, 1, 1, 1, 1],
        "line_num": [1, 1, 1, 2, 2],
    }
    res = _reconstruct_text_and_confidence(data)
    assert res.text == "Python FastAPI\nNoise"
    assert res.word_count == 3
    assert res.valid_confidence_count == 2
    assert res.confidence == 0.85  # (90 + 80) / 2 / 100


def test_extracted_char_limit_truncates_and_clamps_offsets():
    huge_txt = ("A" * (MAX_EXTRACTED_TEXT_CHARS + 500)).encode("utf-8")
    parsed = parse_document_bytes("huge.txt", huge_txt, "text/plain")
    assert len(parsed.full_text) == MAX_EXTRACTED_TEXT_CHARS
    assert parsed.needs_manual_review is True
    assert parsed.pages[0].document_char_end == MAX_EXTRACTED_TEXT_CHARS
    assert any("truncated" in w.lower() for w in parsed.warnings)


def test_no_temp_file_leak_during_ocr_parsing(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp_dir:
        monkeypatch.setenv("TMP", tmp_dir)
        monkeypatch.setenv("TEMP", tmp_dir)
        monkeypatch.setenv("TMPDIR", tmp_dir)
        before = set(os.listdir(tmp_dir))
        pdf_bytes = _make_scanned_pdf(["CLEANUP CHECK"])
        parse_pdf_document(pdf_bytes, ocr_engine=StubOCREngine())
        after = set(os.listdir(tmp_dir))
        assert before == after


# ── F. Upload API Metadata Persistence ───────────────────────────────────────

@pytest.mark.asyncio
async def test_upload_persists_ocr_metadata_when_ocr_fails(async_client, db, monkeypatch):
    """When OCR is unavailable on a scanned PDF, preserve original file & flag manual review."""
    job = Job(title="Backend Engineer", raw_description="Python required.")
    db.add(job)
    await db.commit()

    def _fail_ocr(_img, _lang, _to):
        raise OCRUnavailableError("Tesseract missing")

    from app.services import doc_parser as dp

    monkeypatch.setattr(dp, "get_default_ocr_engine", lambda: StubOCREngine(handler=_fail_ocr))

    pdf_bytes = _make_scanned_pdf(["SCANNED RESUME"])
    resp = await async_client.post(
        f"/api/v1/jobs/{job.id}/candidates/upload",
        files=[("files", ("scanned_synthetic.pdf", pdf_bytes, "application/pdf"))],
    )
    assert resp.status_code == 201
    payload = resp.json()
    assert len(payload) == 1
    assert payload[0]["status"] == "needs_manual_review"
    doc_meta = payload[0]["documents"][0]
    assert doc_meta["extraction_method"] == "ocr_unavailable"
    assert doc_meta["page_count"] == 1
    assert doc_meta["needs_manual_review"] is True
    assert doc_meta["extractor_version"]
    assert doc_meta["extraction_warnings"]

    db_doc = (await db.execute(select(CandidateDocument).where(CandidateDocument.id == doc_meta["id"]))).scalar_one()
    assert os.path.exists(db_doc.file_path)
    assert db_doc.needs_manual_review is True
    assert db_doc.extraction_method == "ocr_unavailable"
