# ==============================================================================
# Tests for NextStep AI — Phase 9 Dashboard Charts & PDF Report Generator
# (tests/test_dashboard_and_pdf.py)
# ==============================================================================
# Run all tests from the project root with:
#     pytest -v
# ==============================================================================

import json
from pathlib import Path

import plotly.graph_objects as go
import pymupdf
import pytest

from modules.job_matcher import match_analysis_to_jobs
from modules.recommendation import generate_recommendations
from modules.resume_analyzer import analyze_resume
from modules.resume_parser import ResumeParseResult
from modules.skill_gap import analyze_skill_gaps
from utils.charts import (
    create_job_match_chart,
    create_score_breakdown_chart,
    create_score_gauge,
    create_skill_gap_chart,
    create_skills_balance_chart,
    create_skills_by_category_chart,
)
from utils.pdf_report import generate_pdf_report


DATA_DIR = Path(__file__).resolve().parent.parent / "data"
TEST_CASES = json.loads((DATA_DIR / "test_cases.json").read_text(encoding="utf-8"))


def _build_full_bundle(resume_text: str, filename: str = "sample_resume.pdf"):
    parse_result = ResumeParseResult(
        success=bool(resume_text.strip()),
        status="ok" if resume_text.strip() else "empty_document",
        message="ok",
        filename=filename,
        file_type="PDF",
        file_size_bytes=len(resume_text.encode("utf-8")),
        text=resume_text,
        page_count=1,
        word_count=len(resume_text.split()),
        char_count=len(resume_text),
    )
    analysis = analyze_resume(resume_text)
    matches = match_analysis_to_jobs(resume_text, analysis)
    recs = generate_recommendations(analysis, matches)
    gaps = analyze_skill_gaps(analysis, matches, recs)
    return parse_result, analysis, matches, recs, gaps


def _case_to_text(case: dict, include_private_contact: bool = False) -> str:
    lines = []
    if include_private_contact:
        lines.append("Contact: private.user@example.com | +91 98765 43210 | https://github.com/private-user")
    lines.extend([
        case["label"],
        f"Summary: {case['summary']}",
        "Education",
        case["education"],
        "Technical Skills",
        ", ".join(case["technical_skills"]),
        "Soft Skills",
        ", ".join(case["soft_skills"]),
        "Projects",
        f"Built a capstone project in {case['expected_top_categories'][0]} using real tools.",
    ])
    return "\n".join(lines)


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        return "\n".join(page.get_text("text") for page in doc)


# --- Plotly Chart Tests ---

@pytest.mark.parametrize("case_id", ["CAND-001", "CAND-005", "CAND-012"])
def test_all_charts_return_valid_figures_for_profiles(case_id: str):
    case = next(c for c in TEST_CASES if c["case_id"] == case_id)
    _, analysis, matches, _, gaps = _build_full_bundle(_case_to_text(case))

    charts = [
        create_score_gauge(analysis),
        create_score_breakdown_chart(analysis),
        create_skills_balance_chart(analysis),
        create_skills_by_category_chart(analysis),
        create_job_match_chart(matches, top_n=10),
        create_skill_gap_chart(gaps),
    ]
    for fig in charts:
        assert isinstance(fig, go.Figure)
        assert fig.layout.title.text


def test_all_charts_handle_empty_resume_gracefully():
    _, analysis, matches, _, gaps = _build_full_bundle("")

    charts = [
        create_score_gauge(analysis),
        create_score_breakdown_chart(analysis),
        create_skills_balance_chart(analysis),
        create_skills_by_category_chart(analysis),
        create_job_match_chart(matches),
        create_skill_gap_chart(gaps),
    ]
    for fig in charts:
        assert isinstance(fig, go.Figure)


# --- ReportLab In-Memory PDF Tests ---

def test_pdf_report_generated_in_memory_with_real_data_and_disclaimers():
    case = TEST_CASES[0]  # CAND-001
    parse_res, analysis, matches, recs, gaps = _build_full_bundle(
        _case_to_text(case, include_private_contact=True),
        filename="candidate_demo_resume.pdf",
    )
    pdf_bytes = generate_pdf_report(
        parse_res, analysis, matches, recs, gaps, learned_skills={"Docker"}
    )

    assert isinstance(pdf_bytes, bytes)
    assert pdf_bytes.startswith(b"%PDF")
    assert len(pdf_bytes) > 2000

    extracted = _extract_pdf_text(pdf_bytes)
    assert "NextStep AI" in extracted
    assert "not official employer ATS scores" in extracted
    assert "do not guarantee employment" in extracted
    assert f"{analysis.total_score} / 100" in extracted
    assert recs.career_direction in extracted
    assert "Python" in extracted
    assert "candidate_demo_resume.pdf" in extracted


def test_pdf_report_excludes_private_contact_details():
    case = TEST_CASES[0]
    parse_res, analysis, matches, recs, gaps = _build_full_bundle(
        _case_to_text(case, include_private_contact=True),
        filename="student@example.com_resume.pdf",
    )
    pdf_bytes = generate_pdf_report(parse_res, analysis, matches, recs, gaps)
    extracted = _extract_pdf_text(pdf_bytes)

    assert "private.user@example.com" not in extracted
    assert "student@example.com" not in extracted
    assert "98765 43210" not in extracted
    assert "github.com/private-user" not in extracted


def test_pdf_report_handles_minimal_and_empty_resumes():
    for text in ("", "Skills: HTML\n"):
        parse_res, analysis, matches, recs, gaps = _build_full_bundle(text)
        pdf_bytes = generate_pdf_report(parse_res, analysis, matches, recs, gaps)
        assert pdf_bytes.startswith(b"%PDF")
        extracted = _extract_pdf_text(pdf_bytes)
        assert "NextStep AI" in extracted
        assert "do not guarantee employment" in extracted


def test_pdf_report_does_not_write_files_to_reports_folder():
    reports_dir = Path(__file__).resolve().parent.parent / "reports"
    before = {p.name for p in reports_dir.iterdir()}

    case = TEST_CASES[0]
    parse_res, analysis, matches, recs, gaps = _build_full_bundle(_case_to_text(case))
    _ = generate_pdf_report(parse_res, analysis, matches, recs, gaps)

    after = {p.name for p in reports_dir.iterdir()}
    assert before == after
