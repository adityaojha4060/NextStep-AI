# ==============================================================================
# Tests for NextStep AI — Resume Parser (tests/test_resume_parser.py)
# ==============================================================================
# Run these tests from the project folder with:
#     pytest -v
#
# All sample PDF and DOCX files are generated IN MEMORY during the test run,
# so no real personal resumes are needed or committed to Git.
# ==============================================================================

import io

import docx
import pymupdf  # PyMuPDF

from modules.resume_parser import (
    MAX_FILE_SIZE_BYTES,
    clean_extracted_text,
    format_file_size,
    parse_resume,
)


# --- Helper functions that build tiny synthetic test files in memory ---

def make_pdf_bytes(pages: list[str], encrypt_password: str | None = None) -> bytes:
    """Create a real PDF in memory with the given text on each page."""
    doc = pymupdf.open()
    for content in pages:
        page = doc.new_page()
        if content:
            page.insert_text((72, 72), content)

    if encrypt_password:
        pdf_bytes = doc.tobytes(
            encryption=pymupdf.PDF_ENCRYPT_AES_256,
            owner_pw=encrypt_password,
            user_pw=encrypt_password,
        )
    else:
        pdf_bytes = doc.tobytes()

    doc.close()
    return pdf_bytes


def make_scanned_pdf_bytes() -> bytes:
    """Create a PDF containing an embedded image and NO selectable text."""
    # Create a tiny 10x10 solid blue image using PyMuPDF's Pixmap
    pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 10, 10), False)
    pixmap.set_rect(pixmap.irect, (30, 80, 180))
    image_bytes = pixmap.tobytes("png")

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_image(pymupdf.Rect(50, 50, 300, 300), stream=image_bytes)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def make_docx_bytes(
    paragraphs: list[str] | None = None,
    table_rows: list[list[str]] | None = None,
    merge_first_row: bool = False,
) -> bytes:
    """Create a real DOCX document in memory with optional paragraphs and table."""
    document = docx.Document()

    for line in paragraphs or []:
        document.add_paragraph(line)

    if table_rows:
        num_cols = max(len(row) for row in table_rows)
        table = document.add_table(rows=len(table_rows), cols=num_cols)
        for row_idx, row_data in enumerate(table_rows):
            for col_idx, value in enumerate(row_data):
                table.cell(row_idx, col_idx).text = value
        if merge_first_row and num_cols >= 2:
            table.cell(0, 0).merge(table.cell(0, 1))

    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


# --- Helper Function Tests ---

def test_format_file_size():
    assert format_file_size(512) == "512 B"
    assert format_file_size(2048) == "2.0 KB"
    assert format_file_size(2 * 1024 * 1024) == "2.00 MB"


def test_clean_extracted_text_normalizes_whitespace():
    raw = "Python   Developer\r\n\r\n\r\nSkills:\xa0SQL,\tGit   "
    cleaned = clean_extracted_text(raw)
    assert cleaned == "Python Developer\n\nSkills: SQL, Git"


# --- PDF Extraction Tests ---

def test_pdf_single_and_multipage_extraction():
    pdf_bytes = make_pdf_bytes([
        "Aarav Sharma\nB.Tech Computer Science\nSkills: Python, SQL",
        "Projects:\nNextStep AI Resume Analyzer",
    ])
    result = parse_resume(pdf_bytes, "aarav_resume.pdf")

    assert result.success is True
    assert result.status == "ok"
    assert result.filename == "aarav_resume.pdf"
    assert result.file_type == "PDF"
    assert result.page_count == 2
    assert result.file_size_bytes == len(pdf_bytes)
    assert result.word_count > 0
    assert result.char_count == len(result.text)
    assert "Aarav Sharma" in result.text
    assert "NextStep AI Resume Analyzer" in result.text


def test_empty_pdf_handled_gracefully():
    pdf_bytes = make_pdf_bytes([""])
    result = parse_resume(pdf_bytes, "blank.pdf")

    assert result.success is False
    assert result.status == "empty_document"
    assert result.page_count == 1


def test_scanned_pdf_detected():
    pdf_bytes = make_scanned_pdf_bytes()
    result = parse_resume(pdf_bytes, "scanned_resume.pdf")

    assert result.success is False
    assert result.status == "scanned_pdf"
    assert result.image_count >= 1
    assert "scanned" in result.message.lower()


def test_corrupted_pdf_handled_gracefully():
    result = parse_resume(b"not a real pdf file content", "broken.pdf")

    assert result.success is False
    assert result.status == "corrupted_file"


def test_encrypted_pdf_handled_gracefully():
    pdf_bytes = make_pdf_bytes(["Secret Resume Text"], encrypt_password="pass")
    result = parse_resume(pdf_bytes, "locked.pdf")

    assert result.success is False
    assert result.status == "encrypted_pdf"
    assert "password" in result.message.lower()


# --- DOCX Extraction Tests ---

def test_docx_extracts_paragraphs_and_tables():
    docx_bytes = make_docx_bytes(
        paragraphs=["Priya Verma", "Education: B.Sc Data Science"],
        table_rows=[
            ["Skills Overview", ""],
            ["Languages", "Python, Java"],
        ],
        merge_first_row=True,
    )
    result = parse_resume(docx_bytes, "priya_resume.docx")

    assert result.success is True
    assert result.status == "ok"
    assert result.filename == "priya_resume.docx"
    assert result.file_type == "DOCX"
    assert result.paragraph_count == 2
    assert result.table_count == 1
    assert result.word_count > 0
    assert "Priya Verma" in result.text
    assert "Python, Java" in result.text
    # Merged header cell text should appear only once (no duplicate "Skills Overview | Skills Overview")
    assert result.text.count("Skills Overview") == 1


def test_empty_docx_handled_gracefully():
    docx_bytes = make_docx_bytes(paragraphs=["   ", ""])
    result = parse_resume(docx_bytes, "empty.docx")

    assert result.success is False
    assert result.status == "empty_document"


def test_corrupted_docx_handled_gracefully():
    result = parse_resume(b"this is definitely not a valid docx", "broken.docx")

    assert result.success is False
    assert result.status == "corrupted_file"


# --- Validation Tests ---

def test_unsupported_format_rejected():
    for name in ("resume.txt", "resume.doc", "resume.png", "resume"):
        result = parse_resume(b"some bytes", name)
        assert result.success is False
        assert result.status == "unsupported_format"


def test_empty_zero_byte_file_rejected():
    result = parse_resume(b"", "empty.pdf")

    assert result.success is False
    assert result.status == "empty_file"
    assert result.file_size_bytes == 0


def test_oversized_file_rejected():
    too_big = b"a" * (MAX_FILE_SIZE_BYTES + 1)
    result = parse_resume(too_big, "huge.pdf")

    assert result.success is False
    assert result.status == "file_too_large"
