# ==============================================================================
# NextStep AI — Resume Parser Module (modules/resume_parser.py)
# ==============================================================================
# Phase 2: Resume Upload and Text Extraction
#
# Purpose:
#   - Safely validate uploaded PDF and DOCX files.
#   - Extract readable text purely IN MEMORY (never writes resumes to disk).
#   - Return clear metadata (filename, type, size, pages/paragraphs, counts).
#   - Gracefully handle unsupported types, empty files, corrupted files,
#     password-protected PDFs, and scanned (image-only) PDFs.
#
# Privacy Note:
#   All processing happens locally on your computer. No uploaded file is
#   saved permanently or sent to any external server or API.
# ==============================================================================

from __future__ import annotations

from dataclasses import dataclass
import io
from pathlib import Path
import re

import docx
from docx.opc.exceptions import PackageNotFoundError
import pymupdf  # PyMuPDF library for reading PDF files


# --- Configuration Constants ---
SUPPORTED_EXTENSIONS = {".pdf", ".docx"}
MAX_FILE_SIZE_MB = 10
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024

# If a PDF has embedded images and fewer than this many non-whitespace
# characters, we treat it as likely scanned (image-only).
MIN_SCANNED_TEXT_CHARS = 25


@dataclass
class ResumeParseResult:
    """Stores the result and basic metadata of parsing one resume file."""

    success: bool
    status: str  # "ok", "unsupported_format", "empty_file", "file_too_large",
                 # "corrupted_file", "encrypted_pdf", "scanned_pdf", "empty_document"
    message: str
    filename: str
    file_type: str = ""
    file_size_bytes: int = 0
    text: str = ""
    page_count: int = 0
    paragraph_count: int = 0
    table_count: int = 0
    image_count: int = 0
    word_count: int = 0
    char_count: int = 0

    @property
    def file_size_display(self) -> str:
        """Return a human-friendly file size string (e.g., '42.5 KB')."""
        return format_file_size(self.file_size_bytes)


def format_file_size(num_bytes: int) -> str:
    """Convert raw bytes into a readable B / KB / MB label."""
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


def clean_extracted_text(raw_text: str) -> str:
    """Clean up messy line breaks and extra spaces while preserving structure.

    This does NOT alter or invent any words from the candidate's resume.
    """
    if not raw_text:
        return ""

    # Normalize Windows/Mac line endings and non-breaking spaces
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\xa0", " ").replace("\u200b", "")

    # Trim trailing spaces on each line and collapse repeated horizontal spaces
    cleaned_lines = []
    for line in text.split("\n"):
        collapsed = re.sub(r"[ \t]+", " ", line).strip()
        cleaned_lines.append(collapsed)

    # Collapse 3+ consecutive blank lines down to a single blank line
    text = "\n".join(cleaned_lines)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def _count_text_stats(text: str) -> tuple[int, int]:
    """Return (word_count, char_count) for cleaned resume text."""
    if not text:
        return 0, 0
    words = text.split()
    return len(words), len(text)


def extract_text_from_pdf(file_bytes: bytes, filename: str) -> ResumeParseResult:
    """Extract text and metadata from a PDF file using PyMuPDF (fitz)."""
    file_size = len(file_bytes)

    try:
        # Open PDF strictly from memory (stream=file_bytes) — no disk writes!
        with pymupdf.open(stream=file_bytes, filetype="pdf") as doc:
            if doc.needs_pass:
                return ResumeParseResult(
                    success=False,
                    status="encrypted_pdf",
                    message=(
                        "This PDF is password-protected. Please remove the password "
                        "protection or upload an unlocked PDF/DOCX file."
                    ),
                    filename=filename,
                    file_type="PDF",
                    file_size_bytes=file_size,
                    page_count=doc.page_count,
                )

            page_count = doc.page_count
            if page_count == 0:
                return ResumeParseResult(
                    success=False,
                    status="empty_document",
                    message="This PDF contains zero pages. Please upload a valid resume.",
                    filename=filename,
                    file_type="PDF",
                    file_size_bytes=file_size,
                    page_count=0,
                )

            page_texts: list[str] = []
            image_count = 0

            for page in doc:
                # Extract visible text sorted in natural reading order
                extracted = page.get_text("text", sort=True)
                if extracted and extracted.strip():
                    page_texts.append(extracted)

                # Count embedded images to help identify scanned PDFs
                image_count += len(page.get_images(full=False))

    except (pymupdf.FileDataError, RuntimeError, ValueError):
        return ResumeParseResult(
            success=False,
            status="corrupted_file",
            message=(
                "Could not read this PDF file. It may be corrupted or not a valid PDF. "
                "Please re-export your resume as a PDF or DOCX and try again."
            ),
            filename=filename,
            file_type="PDF",
            file_size_bytes=file_size,
        )
    except Exception:
        return ResumeParseResult(
            success=False,
            status="corrupted_file",
            message=(
                "An unexpected error occurred while reading this PDF. "
                "Please check the file and try again."
            ),
            filename=filename,
            file_type="PDF",
            file_size_bytes=file_size,
        )

    cleaned_text = clean_extracted_text("\n\n".join(page_texts))
    non_whitespace_chars = len(re.sub(r"\s+", "", cleaned_text))

    # Detect scanned (image-only) PDFs
    if image_count > 0 and non_whitespace_chars < MIN_SCANNED_TEXT_CHARS:
        return ResumeParseResult(
            success=False,
            status="scanned_pdf",
            message=(
                "This PDF appears to be scanned or image-based, so very little selectable "
                "text was found. OCR is not enabled in Phase 2. Please upload a text-based "
                "PDF (exported directly from Word, Google Docs, or LaTeX) or a DOCX file."
            ),
            filename=filename,
            file_type="PDF",
            file_size_bytes=file_size,
            page_count=page_count,
            image_count=image_count,
            text=cleaned_text,
        )

    # Detect empty text-only PDFs
    if not cleaned_text:
        return ResumeParseResult(
            success=False,
            status="empty_document",
            message=(
                "No readable text was found in this PDF. Please make sure the document "
                "is not blank and try again."
            ),
            filename=filename,
            file_type="PDF",
            file_size_bytes=file_size,
            page_count=page_count,
            image_count=image_count,
        )

    word_count, char_count = _count_text_stats(cleaned_text)
    return ResumeParseResult(
        success=True,
        status="ok",
        message="PDF resume text extracted successfully.",
        filename=filename,
        file_type="PDF",
        file_size_bytes=file_size,
        text=cleaned_text,
        page_count=page_count,
        image_count=image_count,
        word_count=word_count,
        char_count=char_count,
    )


def _extract_docx_table_lines(document: docx.document.Document) -> list[str]:
    """Extract text from tables inside a DOCX resume, skipping merged duplicates."""
    table_lines: list[str] = []

    for table in document.tables:
        for row in table.rows:
            seen_cells: set[int] = set()
            row_values: list[str] = []
            for cell in row.cells:
                # Word repeats merged cells in row.cells; track object IDs to avoid duplicates
                cell_id = id(cell._tc)
                if cell_id in seen_cells:
                    continue
                seen_cells.add(cell_id)
                cell_text = clean_extracted_text(cell.text)
                if cell_text:
                    row_values.append(cell_text)
            if row_values:
                table_lines.append(" | ".join(row_values))

    return table_lines


def extract_text_from_docx(file_bytes: bytes, filename: str) -> ResumeParseResult:
    """Extract text and metadata from a DOCX file using python-docx."""
    file_size = len(file_bytes)

    try:
        # Read DOCX strictly from an in-memory BytesIO buffer — no disk writes!
        document = docx.Document(io.BytesIO(file_bytes))
    except (PackageNotFoundError, KeyError, ValueError, Exception):
        return ResumeParseResult(
            success=False,
            status="corrupted_file",
            message=(
                "Could not read this DOCX file. It may be corrupted, renamed from an "
                "older .doc format, or invalid. Please re-save it as a .docx file."
            ),
            filename=filename,
            file_type="DOCX",
            file_size_bytes=file_size,
        )

    paragraphs = [p.text.strip() for p in document.paragraphs if p.text and p.text.strip()]
    table_lines = _extract_docx_table_lines(document)

    combined_parts = []
    if paragraphs:
        combined_parts.append("\n".join(paragraphs))
    if table_lines:
        combined_parts.append("\n".join(table_lines))

    cleaned_text = clean_extracted_text("\n\n".join(combined_parts))
    paragraph_count = len(paragraphs)
    table_count = len(document.tables)

    if not cleaned_text:
        return ResumeParseResult(
            success=False,
            status="empty_document",
            message=(
                "No readable text was found in this DOCX file. Please upload a document "
                "that contains your resume text."
            ),
            filename=filename,
            file_type="DOCX",
            file_size_bytes=file_size,
            paragraph_count=paragraph_count,
            table_count=table_count,
        )

    word_count, char_count = _count_text_stats(cleaned_text)
    return ResumeParseResult(
        success=True,
        status="ok",
        message="DOCX resume text extracted successfully.",
        filename=filename,
        file_type="DOCX",
        file_size_bytes=file_size,
        text=cleaned_text,
        paragraph_count=paragraph_count,
        table_count=table_count,
        word_count=word_count,
        char_count=char_count,
    )


def parse_resume(file_bytes: bytes, filename: str) -> ResumeParseResult:
    """Validate an uploaded resume and extract text from PDF or DOCX bytes.

    Args:
        file_bytes: Raw binary content of the uploaded file.
        filename: Original uploaded filename (used only for format detection
            and display; never used as a file path to write to disk).

    Returns:
        ResumeParseResult containing extracted text or a friendly error status.
    """
    safe_name = Path(filename).name if filename else "unknown"
    extension = Path(safe_name).suffix.lower()
    file_size = len(file_bytes) if file_bytes else 0

    if extension not in SUPPORTED_EXTENSIONS:
        display_ext = extension if extension else "no extension"
        return ResumeParseResult(
            success=False,
            status="unsupported_format",
            message=(
                f"Unsupported file format ({display_ext}). "
                "NextStep AI currently supports PDF (.pdf) and Word (.docx) resumes only."
            ),
            filename=safe_name,
            file_type=extension.lstrip(".").upper() or "UNKNOWN",
            file_size_bytes=file_size,
        )

    if file_size == 0:
        return ResumeParseResult(
            success=False,
            status="empty_file",
            message=(
                "The uploaded file is empty (0 bytes). Please select a valid PDF or DOCX resume."
            ),
            filename=safe_name,
            file_type=extension.lstrip(".").upper(),
            file_size_bytes=0,
        )

    if file_size > MAX_FILE_SIZE_BYTES:
        return ResumeParseResult(
            success=False,
            status="file_too_large",
            message=(
                f"This file is {format_file_size(file_size)}, which exceeds the "
                f"{MAX_FILE_SIZE_MB} MB limit. Please upload a smaller resume file."
            ),
            filename=safe_name,
            file_type=extension.lstrip(".").upper(),
            file_size_bytes=file_size,
        )

    if extension == ".pdf":
        return extract_text_from_pdf(file_bytes, safe_name)

    return extract_text_from_docx(file_bytes, safe_name)
