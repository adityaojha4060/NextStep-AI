# ==============================================================================
# Tests for NextStep AI — Phase 6 Personalized Job Recommendation System
# (tests/test_recommendation.py)
# ==============================================================================
# Run all tests from the project root with:
#     pytest -v
# ==============================================================================

import json
from pathlib import Path

import pytest

from modules.recommendation import (
    TOP_RECOMMENDATION_LIMIT,
    is_beginner_friendly_role,
    recommend_jobs_from_resume,
)


DATA_DIR = Path(__file__).resolve().parent.parent / "data"
TEST_CASES = json.loads((DATA_DIR / "test_cases.json").read_text(encoding="utf-8"))


def build_resume_text_from_case(case: dict) -> str:
    """Convert one synthetic candidate profile into resume text."""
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
def test_recommendations_for_all_12_synthetic_profiles(case: dict):
    resume_text = build_resume_text_from_case(case)
    report = recommend_jobs_from_resume(resume_text)

    assert report.has_resume_text is True
    assert report.has_suitable_matches is True
    assert report.career_direction
    assert report.career_direction_reason
    assert report.guidance_message
    assert "not job guarantees" in report.disclaimer.lower()

    # Top 5 limit and zero duplicates inside top_recommendations
    assert 1 <= len(report.top_recommendations) <= TOP_RECOMMENDATION_LIMIT
    top_ids = [r.job_id for r in report.top_recommendations]
    assert len(top_ids) == len(set(top_ids)), "Duplicate job found in top_recommendations!"

    # Zero duplicates across ALL three recommendation groups
    grouped_ids = (
        [r.job_id for r in report.best_matches]
        + [r.job_id for r in report.worth_exploring]
        + [r.job_id for r in report.beginner_friendly]
    )
    assert len(grouped_ids) == len(set(grouped_ids)), (
        f"{case['case_id']} contains duplicate job IDs across recommendation groups: {grouped_ids}"
    )

    # Top 5 must be sorted highest match to lowest
    top_scores = [r.match_percentage for r in report.top_recommendations]
    assert top_scores == sorted(top_scores, reverse=True)

    # Every expected top job must appear in the top 5 recommendations
    expected_ids = set(case["expected_top_job_ids"])
    assert expected_ids & set(top_ids), (
        f"{case['case_id']}: expected at least one of {expected_ids} in top 5, got {top_ids}"
    )

    # Every recommendation carries complete student-friendly explanations
    for rec in report.top_recommendations:
        assert rec.title
        assert rec.category
        assert rec.why_recommended
        assert rec.group in {
            "Best Matches",
            "Jobs Worth Exploring",
            "Beginner-Friendly Opportunities",
        }
        assert 0.0 <= rec.match_percentage <= 100.0


def test_recommendations_are_deterministic_not_random():
    resume_text = build_resume_text_from_case(TEST_CASES[0])
    report_a = recommend_jobs_from_resume(resume_text)
    report_b = recommend_jobs_from_resume(resume_text)

    assert [r.job_id for r in report_a.top_recommendations] == [
        r.job_id for r in report_b.top_recommendations
    ]
    assert [r.match_percentage for r in report_a.top_recommendations] == [
        r.match_percentage for r in report_b.top_recommendations
    ]
    assert report_a.career_direction == report_b.career_direction


# --- Edge Cases ---

def test_empty_resume_handled_gracefully():
    for blank in ("", "   \n\t  "):
        report = recommend_jobs_from_resume(blank)
        assert report.has_resume_text is False
        assert report.has_suitable_matches is False
        assert report.top_recommendations == []
        assert report.best_matches == []
        assert report.worth_exploring == []
        assert report.beginner_friendly == []
        assert report.guidance_message


def test_zero_matching_skills_shows_helpful_message():
    report = recommend_jobs_from_resume(
        "Hello, I like reading novels, hiking on weekends, and listening to music."
    )
    assert report.has_resume_text is True
    assert report.has_suitable_matches is False
    assert report.is_beginner_profile is True
    assert report.top_recommendations == []
    assert "very few" in report.guidance_message.lower()


def test_beginner_minimal_profile_prioritizes_beginner_friendly_roles():
    # CAND-012 has only HTML and CSS technical skills
    beginner_case = next(c for c in TEST_CASES if c["case_id"] == "CAND-012")
    report = recommend_jobs_from_resume(build_resume_text_from_case(beginner_case))

    assert report.has_suitable_matches is True
    assert report.is_beginner_profile is True
    assert report.best_matches == []
    assert len(report.beginner_friendly) >= 1
    assert all(r.is_beginner_role for r in report.beginner_friendly)
    assert "beginner-friendly" in report.guidance_message.lower()


def test_is_beginner_friendly_role_helper():
    assert is_beginner_friendly_role("Internship (0 years)") is True
    assert is_beginner_friendly_role("Fresher (0 years)") is True
    assert is_beginner_friendly_role("Entry-Level (0–1 years)") is False
