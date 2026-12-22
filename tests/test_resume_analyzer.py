# ==============================================================================
# Tests for NextStep AI — Phase 4 Resume Analysis Engine
# (tests/test_resume_analyzer.py)
# ==============================================================================
# Run all tests from the project root with:
#     pytest -v
# ==============================================================================

import json
from pathlib import Path

import pytest

from modules.resume_analyzer import SCORE_WEIGHTS, analyze_resume
from modules.skill_extractor import extract_skills, load_skills_data


TEST_CASES_PATH = Path(__file__).resolve().parent.parent / "data" / "test_cases.json"
TEST_CASES = json.loads(TEST_CASES_PATH.read_text(encoding="utf-8"))


def build_resume_text_from_case(case: dict) -> str:
    """Convert one synthetic profile from data/test_cases.json into resume text."""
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
            f"Built an academic capstone project focusing on {case['expected_top_categories'][0]}.",
            f"Experience Level: {case['experience_level']}",
        ]
    )


# --- Skill Extractor Tests ---

def test_alias_recognition_js_ml_nlp_and_more():
    text = (
        "Skills: JS, TS, ML, NLP, LLM, sklearn, Postgres, Mongo, "
        "REST API, k8s, CI/CD, AWS, EDA, OOP, DSA, JWT, OWASP"
    )
    result = extract_skills(text)

    expected = {
        "JavaScript",
        "TypeScript",
        "Machine Learning",
        "Natural Language Processing",
        "Large Language Models",
        "Scikit-learn",
        "PostgreSQL",
        "MongoDB",
        "REST APIs",
        "Kubernetes Basics",
        "CI/CD",
        "AWS Basics",
        "Exploratory Data Analysis",
        "Object-Oriented Programming",
        "Data Structures & Algorithms",
        "Authentication & JWT",
        "OWASP Top 10",
    }
    assert expected.issubset(set(result.technical_skills))
    assert result.matched_aliases.get("JS") == "JavaScript"
    assert result.matched_aliases.get("ML") == "Machine Learning"
    assert result.matched_aliases.get("NLP") == "Natural Language Processing"


def test_no_false_positives_for_java_git_c_r_or_cv():
    text = (
        "Curriculum Vitae (CV)\n"
        "Profile: Strong interest in JavaScript apps hosted on GitHub.\n"
        "Education: B.Sc. Computer Science, Grade C in elective course.\n"
        "References available upon request."
    )
    result = extract_skills(text)

    assert "JavaScript" in result.technical_skills
    assert "GitHub" in result.technical_skills
    # Should NOT falsely match substring/ambiguous tokens
    assert "Java" not in result.technical_skills
    assert "Git" not in result.technical_skills
    assert "C" not in result.technical_skills
    assert "R" not in result.technical_skills
    assert "Computer Vision" not in result.technical_skills


def test_short_programming_languages_c_cpp_and_r_match_when_listed():
    text = "Technical Skills: C, C++, R, Python, SQL"
    result = extract_skills(text)

    assert {"C", "C++", "R", "Python", "SQL"}.issubset(set(result.technical_skills))


# --- Parametrized Tests Over All 12 Synthetic Candidate Profiles ---

@pytest.mark.parametrize("case", TEST_CASES, ids=[c["case_id"] for c in TEST_CASES])
def test_analyze_all_synthetic_test_cases(case: dict):
    resume_text = build_resume_text_from_case(case)
    analysis = analyze_resume(resume_text)

    # Every expected technical and soft skill from test_cases.json must be recovered
    expected_tech = set(case["technical_skills"])
    expected_soft = set(case["soft_skills"])
    actual_tech = set(analysis.skills.technical_skills)
    actual_soft = set(analysis.skills.soft_skills)

    assert expected_tech.issubset(actual_tech), (
        f"{case['case_id']} missing technical skills: {expected_tech - actual_tech}"
    )
    assert expected_soft.issubset(actual_soft), (
        f"{case['case_id']} missing soft skills: {expected_soft - actual_soft}"
    )

    # Education and Projects were present in our synthetic text
    assert analysis.education.found is True
    assert analysis.projects.found is True

    # Score transparency invariants
    assert 0 <= analysis.total_score <= 100
    assert sum(item.score for item in analysis.score_breakdown.values()) == analysis.total_score
    assert sum(item.max_score for item in analysis.score_breakdown.values()) == 100
    assert "not an official ats score" in analysis.score_label.lower()

    # No invented Experience section (none was included in the synthetic text)
    assert analysis.experience.found is False
    assert any("experience" in msg.lower() for msg in analysis.missing_information)


# --- Edge Case & Honesty Tests ---

def test_empty_and_whitespace_resume_handled_safely():
    for empty_input in ("", "   \n\t\n  "):
        analysis = analyze_resume(empty_input)
        assert analysis.total_score == 0
        assert analysis.rating == "No Text Provided"
        assert analysis.skills.technical_skills == []
        assert analysis.skills.soft_skills == []
        assert analysis.education.found is False
        assert analysis.projects.found is False
        assert analysis.experience.found is False
        assert analysis.strengths == []
        assert len(analysis.missing_information) >= 1
        assert len(analysis.suggestions) >= 1


def test_minimal_skills_resume_does_not_invent_details():
    text = "Student Resume\nSkills: HTML, CSS\n"
    analysis = analyze_resume(text)

    assert analysis.skills.technical_skills == ["CSS", "HTML"]
    assert analysis.skills.soft_skills == []
    assert analysis.education.found is False
    assert analysis.projects.found is False
    assert analysis.experience.found is False
    assert analysis.score_breakdown["technical_skills"].score == 8
    assert analysis.total_score < 20
    assert len(analysis.missing_information) >= 4
    assert len(analysis.suggestions) >= 4


def test_strong_complete_resume_scores_high():
    text = """
    Career Objective
    Motivated computer science student seeking an entry-level Python Developer role.
    Contact: student@example.com | +91 98765 43210 | https://github.com/example

    Education
    B.Tech in Computer Science, Sample University, 2026, CGPA 8.7

    Technical Skills
    Python, SQL, PostgreSQL, Git, GitHub, FastAPI, REST APIs, Docker, Pandas, pytest

    Soft Skills
    Communication, Teamwork, Problem Solving, Analytical Thinking

    Projects
    NextStep AI — Resume Analyzer and Job Matcher
    Built a modular Python and Streamlit application to extract PDF and DOCX text locally,
    detect skills using structured JSON taxonomies, and calculate transparent quality scores.
    Implemented automated pytest test suites verifying parsing and analysis accuracy.

    Internship Experience
    Software Development Intern — Demo Tech Labs (May 2025 – July 2025)
    Assisted engineers in creating REST API endpoints using FastAPI and PostgreSQL.
    Wrote pytest unit tests and fixed backend defects tracked through sprint reviews.

    Certifications
    Python for Data Science and AI Certificate
    """
    analysis = analyze_resume(text)

    assert analysis.education.found is True
    assert analysis.projects.found is True
    assert analysis.experience.found is True
    assert analysis.summary_found is True
    assert analysis.certifications_found is True
    assert analysis.has_email is True
    assert analysis.has_phone is True
    assert analysis.has_links is True
    assert analysis.total_score >= 95
    assert analysis.rating == "Strong"
    assert sum(SCORE_WEIGHTS.values()) == 100
    assert sum(item.score for item in analysis.score_breakdown.values()) == analysis.total_score


def test_skills_data_loads_cleanly():
    data = load_skills_data()
    assert "technical_skills" in data
    assert "soft_skills" in data
    assert "skill_aliases" in data
