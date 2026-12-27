import io
import fitz
import docx
import pytest
from app.services.doc_parser import (
    parse_pdf_bytes,
    parse_docx_bytes,
    extract_text_from_file,
    DocumentParsingError,
)


def test_parse_pdf_bytes():
    # Create an in-memory PDF using PyMuPDF
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((50, 50), "Machine Learning Engineer required skills: Python, PyTorch.")
    pdf_bytes = doc.write()
    doc.close()

    text = parse_pdf_bytes(pdf_bytes)
    assert "Machine Learning Engineer" in text
    assert "PyTorch" in text


def test_parse_docx_bytes():
    # Create an in-memory DOCX using python-docx
    doc = docx.Document()
    doc.add_paragraph("Senior AI Engineer position. Must have FastAPI and PostgreSQL experience.")
    stream = io.BytesIO()
    doc.save(stream)
    docx_bytes = stream.getvalue()

    text = parse_docx_bytes(docx_bytes)
    assert "Senior AI Engineer position" in text
    assert "FastAPI" in text


def test_extract_text_from_file_unsupported():
    with pytest.raises(DocumentParsingError) as exc_info:
        extract_text_from_file("unsupported.exe", b"binary content")
    assert "Unsupported file type" in str(exc_info.value)


def test_empty_document_error():
    with pytest.raises(DocumentParsingError):
        parse_pdf_bytes(b"")


def test_parse_txt_document_no_fabricated_pages():
    from app.services.doc_parser import parse_document_bytes

    raw = b"Candidate Name: Priya\nSkills: Python, FastAPI, PostgreSQL"
    parsed = parse_document_bytes("resume.txt", raw, "text/plain")
    assert "Python, FastAPI, PostgreSQL" in parsed.full_text
    assert parsed.extraction_method == "txt_utf8"
    assert parsed.page_count is None
    assert len(parsed.pages) == 1
    assert parsed.pages[0].page_number is None
    assert parsed.pages[0].document_char_start == 0
    assert parsed.pages[0].document_char_end == len(parsed.full_text)
    assert parsed.ocr_confidence is None
    assert parsed.needs_manual_review is False


def test_parse_docx_document_no_fabricated_pages():
    from app.services.doc_parser import parse_document_bytes

    doc = docx.Document()
    doc.add_paragraph("Senior Platform Engineer with Docker and PostgreSQL.")
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Skill"
    table.cell(0, 1).text = "Kubernetes"
    stream = io.BytesIO()
    doc.save(stream)

    parsed = parse_document_bytes(
        "resume.docx",
        stream.getvalue(),
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    assert "Docker and PostgreSQL" in parsed.full_text
    assert "Skill | Kubernetes" in parsed.full_text
    assert parsed.extraction_method == "docx_xml"
    assert parsed.page_count is None
    assert len(parsed.pages) == 1
    assert parsed.pages[0].page_number is None
    assert parsed.ocr_confidence is None
