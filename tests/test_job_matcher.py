# ==============================================================================
# Tests for NextStep AI — Phase 5 Job Matching Engine
# (tests/test_job_matcher.py)
# ==============================================================================
# Run all tests from the project root with:
#     pytest -v
# ==============================================================================

import json
from pathlib import Path

import pytest

from modules.job_matcher import (
    MATCH_WEIGHTS,
    load_jobs_data,
    match_resume_to_jobs,
)


DATA_DIR = Path(__file__).resolve().parent.parent / "data"
TEST_CASES = json.loads((DATA_DIR / "test_cases.json").read_text(encoding="utf-8"))
JOBS_DATA = load_jobs_data()


def build_resume_text_from_case(case: dict) -> str:
    """Convert a synthetic candidate profile into resume text for matching."""
    return "\n".join(
        [
            case["label"],
            f"Summary: {case['summary']}",
            "",
            "Education",
            case["education"],
            "",
            "Technical Skills",
            ", ".join(case["technical_skills"]),
            "",
            "Soft Skills",
            ", ".join(case["soft_skills"]),
            "",
            "Projects",
            f"Built an academic capstone project in {case['expected_top_categories'][0]}.",
        ]
    )


# --- Parametrized Tests Across All 12 Synthetic Profiles ---

@pytest.mark.parametrize("case", TEST_CASES, ids=[c["case_id"] for c in TEST_CASES])
def test_expected_top_jobs_rank_highly_for_all_12_profiles(case: dict):
    resume_text = build_resume_text_from_case(case)
    summary = match_resume_to_jobs(resume_text, jobs=JOBS_DATA)

    assert summary.has_resume_text is True
    assert summary.total_jobs_evaluated == len(JOBS_DATA)
    assert len(summary.matches) == len(JOBS_DATA)
    assert "not an employer ats score" in summary.disclaimer.lower()

    # Ensure strictly non-increasing match percentage ranking
    percentages = [m.match_percentage for m in summary.matches]
    assert percentages == sorted(percentages, reverse=True)

    # Every match must stay in [0, 100] and include required display fields
    for item in summary.matches:
        assert 0.0 <= item.match_percentage <= 100.0
        assert item.title
        assert item.category
        assert item.explanation
        # Score breakdown must approximately equal match_percentage (rounding tolerance)
        assert abs(sum(item.score_breakdown.values()) - item.match_percentage) <= 0.3

    # At least one expected top job_id must appear in the top 3 matches
    top_3_ids = {m.job_id for m in summary.matches[:3]}
    expected_ids = set(case["expected_top_job_ids"])
    assert top_3_ids & expected_ids, (
        f"{case['case_id']}: expected one of {expected_ids} in top 3, "
        f"got {[(m.job_id, m.title, m.match_percentage) for m in summary.matches[:3]]}"
    )

    # And the #1 job's category should match one of the expected categories
    assert summary.matches[0].category in case["expected_top_categories"], (
        f"{case['case_id']}: expected top category in {case['expected_top_categories']}, "
        f"got {summary.matches[0].job_id} ({summary.matches[0].category}) at {summary.matches[0].match_percentage}%"
    )


# --- False Match Prevention Tests ---

def test_java_does_not_match_javascript_jobs():
    # Pure JavaScript frontend resume — ZERO Java experience
    resume_text = """
    Education: BCA
    Technical Skills: JavaScript, HTML, CSS, React, Responsive Design, Git
    Soft Skills: Attention to Detail, Collaboration
    """
    summary = match_resume_to_jobs(resume_text, jobs=JOBS_DATA)
    by_id = {m.job_id: m for m in summary.matches}

    java_job = by_id["JOB-003"]  # Junior Java Developer (requires Java)
    assert "Java" not in java_job.matching_required_skills
    assert "Java" in java_job.missing_required_skills

    js_frontend_job = by_id["JOB-006"]  # Frontend Developer Intern
    assert "JavaScript" in js_frontend_job.matching_required_skills
    assert js_frontend_job.match_percentage > java_job.match_percentage


def test_alias_skills_contribute_to_job_match():
    # Uses aliases JS, ML, NLP, sklearn instead of full names
    resume_text = """
    Education: B.Tech CS
    Technical Skills: Python, ML, NLP, sklearn, Pandas
    Soft Skills: Analytical Thinking, Attention to Detail, Communication
    """
    summary = match_resume_to_jobs(resume_text, jobs=JOBS_DATA)
    by_id = {m.job_id: m for m in summary.matches}

    ml_job = by_id["JOB-013"]  # Machine Learning Intern
    assert "Machine Learning" in ml_job.matching_required_skills
    assert "Scikit-learn" in ml_job.matching_required_skills


# --- Edge Cases ---

def test_empty_and_whitespace_resume_handled_safely():
    for blank in ("", "   \n\t  "):
        summary = match_resume_to_jobs(blank, jobs=JOBS_DATA)
        assert summary.has_resume_text is False
        assert summary.matches == []
        assert summary.total_jobs_evaluated == len(JOBS_DATA)


def test_very_few_skills_produces_partial_honest_scores():
    resume_text = "Skills: HTML\n"
    summary = match_resume_to_jobs(resume_text, jobs=JOBS_DATA)

    assert summary.has_resume_text is True
    assert len(summary.matches) == len(JOBS_DATA)
    # Scores should stay modest — never falsely claiming a high match
    assert summary.matches[0].match_percentage < 40.0
    assert "HTML" in summary.matches[0].matching_required_skills
    assert len(summary.matches[0].missing_required_skills) >= 1


def test_match_weights_sum_to_100():
    assert abs(sum(MATCH_WEIGHTS.values()) - 100.0) < 1e-9
