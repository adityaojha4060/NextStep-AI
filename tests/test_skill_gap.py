# ==============================================================================
# Tests for NextStep AI — Phase 7 Skill Gap Analysis & Learning Roadmap
# (tests/test_skill_gap.py)
# ==============================================================================
# Run all tests from the project root with:
#     pytest -v
# ==============================================================================

import json
from pathlib import Path

import pytest

from modules.job_matcher import match_analysis_to_jobs
from modules.recommendation import generate_recommendations
from modules.resume_analyzer import analyze_resume
from modules.skill_gap import analyze_skill_gaps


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


def run_pipeline(resume_text: str):
    """Run Phases 4 -> 5 -> 6 -> 7 end to end."""
    analysis = analyze_resume(resume_text)
    match_summary = match_analysis_to_jobs(resume_text, analysis)
    rec_report = generate_recommendations(analysis, match_summary)
    return analyze_skill_gaps(analysis, match_summary, rec_report)


# --- Parametrized Tests Over All 12 Synthetic Profiles ---

@pytest.mark.parametrize("case", TEST_CASES, ids=[c["case_id"] for c in TEST_CASES])
def test_skill_gap_for_all_12_synthetic_profiles(case: dict):
    gap_report = run_pipeline(build_resume_text_from_case(case))

    assert gap_report.has_resume_text is True
    assert gap_report.has_recommendations is True
    assert 1 <= len(gap_report.analyzed_job_titles) <= 5
    assert "does not guarantee employment" in gap_report.disclaimer.lower()

    # No candidate's existing skill should ever appear as a missing gap skill
    candidate_existing = set(gap_report.all_candidate_tech_skills)
    missing_skills = {item.skill for item in gap_report.gap_items}
    assert candidate_existing.isdisjoint(missing_skills), (
        f"{case['case_id']} listed already-known skill(s) as missing: "
        f"{candidate_existing & missing_skills}"
    )

    # Priority rule invariants must hold for every missing skill
    for item in gap_report.gap_items:
        assert item.relevant_jobs
        assert item.job_count == len(item.relevant_jobs)
        assert item.practical_exercise
        assert item.project_idea
        if item.priority == "High":
            assert len(item.required_in_jobs) >= 2
        elif item.priority == "Medium":
            assert len(item.required_in_jobs) == 1
        elif item.priority == "Low":
            assert len(item.required_in_jobs) == 0
            assert len(item.preferred_in_jobs) >= 1
        else:
            pytest.fail(f"Unexpected priority value: {item.priority}")

    # Gap counts across tiers must sum exactly to total gap_items
    assert (
        len(gap_report.high_priority)
        + len(gap_report.medium_priority)
        + len(gap_report.low_priority)
        == len(gap_report.gap_items)
    )

    # Shared skills must appear in 2+ recommended roles
    for shared in gap_report.shared_skills:
        assert shared["job_count"] >= 2
        assert shared["status"] in {"Already Have", "Missing"}

    # Roadmap stage ordering must be Step 1 -> Step 2 -> Step 3 (only non-empty stages)
    stage_names = [stage.stage_name for stage in gap_report.roadmap_stages]
    if gap_report.high_priority:
        assert stage_names[0].startswith("Step 1")
    for stage in gap_report.roadmap_stages:
        assert stage.skills


# --- Edge Cases ---

def test_empty_resume_handled_safely():
    for blank in ("", "   \n\t  "):
        gap_report = run_pipeline(blank)
        assert gap_report.has_resume_text is False
        assert gap_report.has_recommendations is False
        assert gap_report.gap_items == []
        assert gap_report.roadmap_stages == []
        assert gap_report.guidance_message


def test_zero_matching_skills_resume_handled_safely():
    gap_report = run_pipeline("I enjoy painting, cooking, and walking in the park.")
    assert gap_report.has_resume_text is True
    assert gap_report.has_recommendations is False
    assert gap_report.gap_items == []
    assert gap_report.roadmap_stages == []
    assert "fundamentals" in gap_report.guidance_message.lower()


def test_beginner_minimal_profile_has_actionable_roadmap():
    # CAND-012 has only HTML & CSS technical skills
    beginner = next(c for c in TEST_CASES if c["case_id"] == "CAND-012")
    gap_report = run_pipeline(build_resume_text_from_case(beginner))

    assert gap_report.has_recommendations is True
    assert "HTML" in gap_report.existing_skills
    assert "CSS" in gap_report.existing_skills
    assert len(gap_report.high_priority) >= 1
    assert any(stage.stage_name.startswith("Step 1") for stage in gap_report.roadmap_stages)
    # JavaScript should be a top missing skill for a beginner web profile
    assert "JavaScript" in {item.skill for item in gap_report.gap_items}
