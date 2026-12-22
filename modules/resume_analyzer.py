# ==============================================================================
# NextStep AI — Resume Analyzer Module (modules/resume_analyzer.py)
# ==============================================================================
# Phase 4: Resume Analysis Engine
#
# Purpose:
#   - Detect core resume sections (Education, Projects, Experience, Summary,
#     Certifications) and basic contact/link presence directly from text.
#   - Extract technical and soft skills using modules/skill_extractor.py.
#   - Calculate a transparent 100-point Resume Quality Score (explicitly NOT
#     an official ATS score) with an itemized breakdown.
#   - Generate evidence-based strengths, missing information, and actionable
#     suggestions without inventing candidate skills or qualifications.
#
# Privacy Note:
#   Contact checks store only True/False booleans — never saving emails or
#   phone numbers to disk or sending them anywhere externally.
# ==============================================================================

from __future__ import annotations

from dataclasses import dataclass, field
import re

from modules.skill_extractor import SkillExtractionResult, extract_skills


# --- Transparent 100-Point Scoring Weights ---
SCORE_WEIGHTS = {
    "technical_skills": 30,
    "soft_skills": 10,
    "education": 15,
    "projects": 20,
    "experience": 15,
    "completeness": 10,
}

SCORE_LABEL = "NextStep AI Resume Quality Score (not an official ATS score)"

# --- Section Heading Recognition Patterns ---
SECTION_HEADING_PATTERNS: dict[str, re.Pattern[str]] = {
    "education": re.compile(
        r"^(education|academic\s+background|academic\s+details|qualifications|"
        r"educational\s+qualifications|academics)\s*:?$",
        re.IGNORECASE,
    ),
    "projects": re.compile(
        r"^(projects|academic\s+projects|personal\s+projects|key\s+projects|"
        r"technical\s+projects|capstone\s+project|selected\s+projects|portfolio)\s*:?$",
        re.IGNORECASE,
    ),
    "experience": re.compile(
        r"^(experience|work\s+experience|professional\s+experience|"
        r"internships?|internship\s+experience|employment\s+history|"
        r"industrial\s+training|training\s+&\s+internships?|work\s+history)\s*:?$",
        re.IGNORECASE,
    ),
    "skills": re.compile(
        r"^(skills|technical\s+skills|core\s+skills|key\s+skills|"
        r"skills\s+&\s+tools|technologies|tools\s+&\s+technologies)\s*:?$",
        re.IGNORECASE,
    ),
    "summary": re.compile(
        r"^(summary|professional\s+summary|profile|career\s+objective|"
        r"objective|about\s+me)\s*:?$",
        re.IGNORECASE,
    ),
    "certifications": re.compile(
        r"^(certifications?|certificates?|achievements?|awards?|"
        r"honors?\s+&\s+awards?|licenses?\s+&\s+certifications?|courses?)\s*:?$",
        re.IGNORECASE,
    ),
    "other": re.compile(
        r"^(languages|interests|hobbies|references|declaration|"
        r"extra[- ]curricular(?:\s+activities)?|activities|publications)\s*:?$",
        re.IGNORECASE,
    ),
}

# Inline fallback pattern for education when no formal heading is used
EDUCATION_KEYWORD_PATTERN = re.compile(
    r"\b("
    r"b\.?\s?tech|b\.?\s?e\.?|b\.?\s?sc\.?|bca|mca|m\.?\s?tech|m\.?\s?e\.?|m\.?\s?sc\.?|"
    r"b\.?\s?com|bba|mba|bachelor(?:'s)?|master(?:'s)?|diploma|"
    r"computer\s+science|information\s+technology|data\s+science|"
    r"university|institute\s+of\s+technology|college|cgpa|gpa"
    r")\b",
    re.IGNORECASE,
)

# Boolean-only contact & profile link patterns (values are NOT stored)
EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_PATTERN = re.compile(
    r"(?:\+?\d{1,3}[\s-]+)?(?:\d{5}[\s-]\d{5}|\(?\d{3}\)?[\s-]\d{3}[\s-]\d{4}|\d{10})\b"
)
LINK_PATTERN = re.compile(r"(?:github\.com|linkedin\.com|https?://|portfolio)", re.IGNORECASE)


@dataclass
class SectionDetail:
    """Extracted lines and status for a single detected resume section."""

    name: str
    found: bool
    lines: list[str] = field(default_factory=list)
    detected_via: str = ""  # "heading", "keyword", or ""

    @property
    def word_count(self) -> int:
        return sum(len(line.split()) for line in self.lines)


@dataclass
class ScoreComponent:
    """One row of the transparent 100-point quality score breakdown."""

    label: str
    score: int
    max_score: int
    explanation: str


@dataclass
class ResumeAnalysisResult:
    """Complete structured output from analyzing a resume locally."""

    score_label: str
    total_score: int
    rating: str
    word_count: int
    skills: SkillExtractionResult
    education: SectionDetail
    projects: SectionDetail
    experience: SectionDetail
    summary_found: bool
    certifications_found: bool
    has_email: bool
    has_phone: bool
    has_links: bool
    completeness_checklist: dict[str, bool]
    score_breakdown: dict[str, ScoreComponent]
    strengths: list[str]
    missing_information: list[str]
    suggestions: list[str]


def _identify_heading(line: str) -> str | None:
    """Return the section name if a short line matches a known resume heading."""
    cleaned = line.strip(" -–—•*\t")
    if not cleaned or len(cleaned) > 45:
        return None
    for section_name, pattern in SECTION_HEADING_PATTERNS.items():
        if pattern.match(cleaned):
            return section_name
    return None


def _split_into_sections(text: str) -> dict[str, SectionDetail]:
    """Group resume lines under recognized headings without altering wording."""
    sections = {
        "education": SectionDetail(name="Education", found=False),
        "projects": SectionDetail(name="Projects", found=False),
        "experience": SectionDetail(name="Experience", found=False),
        "summary": SectionDetail(name="Summary / Objective", found=False),
        "certifications": SectionDetail(name="Certifications / Achievements", found=False),
    }

    current_section: str | None = None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        heading = _identify_heading(line)
        if heading is not None:
            current_section = heading
            if heading in sections:
                sections[heading].found = True
                sections[heading].detected_via = "heading"
            continue

        # Also handle inline single-line headers like "Education: B.Tech CS"
        inline_match = re.match(
            r"^(education|projects?|experience|internships?|summary|objective|certifications?)\s*:\s*(.+)$",
            line,
            re.IGNORECASE,
        )
        if inline_match:
            key_raw = inline_match.group(1).lower()
            value = inline_match.group(2).strip()
            if key_raw.startswith("education"):
                target = "education"
            elif key_raw.startswith("project"):
                target = "projects"
            elif key_raw.startswith(("experience", "internship")):
                target = "experience"
            elif key_raw.startswith(("summary", "objective")):
                target = "summary"
            else:
                target = "certifications"

            sections[target].found = True
            sections[target].detected_via = "heading"
            if value:
                sections[target].lines.append(value)
            current_section = target
            continue

        if current_section in sections:
            sections[current_section].lines.append(line)

    # Keyword fallback for Education only (common in compact/single-column student resumes)
    if not sections["education"].found:
        edu_lines = [
            line.strip()
            for line in text.splitlines()
            if line.strip() and EDUCATION_KEYWORD_PATTERN.search(line)
        ]
        if edu_lines:
            sections["education"].found = True
            sections["education"].detected_via = "keyword"
            sections["education"].lines = edu_lines[:5]

    return sections


def _get_rating_label(score: int) -> str:
    """Convert a 0-100 score into a friendly qualitative tier."""
    if score >= 80:
        return "Strong"
    if score >= 60:
        return "Good"
    if score >= 35:
        return "Developing"
    return "Needs Improvement"


def analyze_resume(
    resume_text: str,
    skills_data: dict | None = None,
) -> ResumeAnalysisResult:
    """Analyze extracted resume text and produce a transparent quality report.

    Never invents skills, degrees, projects, or work experience that are not
    actually present in the text.
    """
    cleaned = (resume_text or "").strip()

    # Handle empty / whitespace-only resumes safely
    if not cleaned:
        empty_breakdown = {
            "technical_skills": ScoreComponent("Technical Skills", 0, SCORE_WEIGHTS["technical_skills"], "No text available to scan for technical skills."),
            "soft_skills": ScoreComponent("Soft Skills", 0, SCORE_WEIGHTS["soft_skills"], "No text available to scan for soft skills."),
            "education": ScoreComponent("Education", 0, SCORE_WEIGHTS["education"], "No Education section detected."),
            "projects": ScoreComponent("Projects", 0, SCORE_WEIGHTS["projects"], "No Projects section detected."),
            "experience": ScoreComponent("Experience / Internships", 0, SCORE_WEIGHTS["experience"], "No Experience or Internship section detected."),
            "completeness": ScoreComponent("Completeness & Structure", 0, SCORE_WEIGHTS["completeness"], "Resume text is empty."),
        }
        return ResumeAnalysisResult(
            score_label=SCORE_LABEL,
            total_score=0,
            rating="No Text Provided",
            word_count=0,
            skills=SkillExtractionResult(),
            education=SectionDetail(name="Education", found=False),
            projects=SectionDetail(name="Projects", found=False),
            experience=SectionDetail(name="Experience", found=False),
            summary_found=False,
            certifications_found=False,
            has_email=False,
            has_phone=False,
            has_links=False,
            completeness_checklist={
                "Contact Info (Email or Phone)": False,
                "Professional / Portfolio Links": False,
                "Summary or Certifications": False,
                "Education Section": False,
                "Technical Skills": False,
                "Soft Skills": False,
                "Projects Section": False,
                "Experience / Internships": False,
                "Readable Length (120–1000 words)": False,
            },
            score_breakdown=empty_breakdown,
            strengths=[],
            missing_information=[
                "No readable resume text was provided for analysis.",
            ],
            suggestions=[
                "Upload a text-based PDF or DOCX resume containing your education, skills, and projects.",
            ],
        )

    word_count = len(cleaned.split())
    skills_result = extract_skills(cleaned, skills_data=skills_data)
    sections = _split_into_sections(cleaned)

    education = sections["education"]
    projects = sections["projects"]
    experience = sections["experience"]
    summary_found = sections["summary"].found
    certifications_found = sections["certifications"].found

    # Boolean-only contact presence checks
    has_email = bool(EMAIL_PATTERN.search(cleaned))
    has_phone = bool(PHONE_PATTERN.search(cleaned))
    has_links = bool(LINK_PATTERN.search(cleaned))

    # --- 1. Technical Skills (0–30 pts) ---
    tech_count = len(skills_result.technical_skills)
    tech_score = min(SCORE_WEIGHTS["technical_skills"], tech_count * 4)
    tech_note = (
        f"Detected {tech_count} technical skill(s). "
        "4 pts per skill, capped at 30 pts (8+ skills earn full marks)."
    )

    # --- 2. Soft Skills (0–10 pts) ---
    soft_count = len(skills_result.soft_skills)
    soft_score = min(SCORE_WEIGHTS["soft_skills"], round(soft_count * (10 / 3)))
    soft_note = (
        f"Detected {soft_count} soft skill(s). "
        "3+ soft skills earn full marks (10 pts)."
    )

    # --- 3. Education (0–15 pts) ---
    if education.found:
        edu_score = SCORE_WEIGHTS["education"]
        edu_note = f"Education details detected (via {education.detected_via})."
    else:
        edu_score = 0
        edu_note = "No Education section or degree details detected."

    # --- 4. Projects (0–20 pts) ---
    if projects.found and (len(projects.lines) >= 2 or projects.word_count >= 20):
        proj_score = SCORE_WEIGHTS["projects"]
        proj_note = f"Detailed Projects section detected ({projects.word_count} words)."
    elif projects.found:
        proj_score = 10
        proj_note = "Projects heading found, but details look brief. Add descriptions and tools used."
    else:
        proj_score = 0
        proj_note = "No Projects section detected."

    # --- 5. Experience / Internships (0–15 pts) ---
    if experience.found and (len(experience.lines) >= 2 or experience.word_count >= 15):
        exp_score = SCORE_WEIGHTS["experience"]
        exp_note = f"Experience/Internship details detected ({experience.word_count} words)."
    elif experience.found:
        exp_score = 8
        exp_note = "Experience heading found, but details look brief."
    else:
        exp_score = 0
        exp_note = "No Experience or Internship section found (common for freshers)."

    # --- 6. Completeness & Structure (0–10 pts) ---
    comp_score = 0
    comp_parts = []
    if has_email or has_phone:
        comp_score += 3
        comp_parts.append("contact info (+3)")
    if has_links:
        comp_score += 2
        comp_parts.append("portfolio/GitHub/LinkedIn link (+2)")
    if 120 <= word_count <= 1000:
        comp_score += 3
        comp_parts.append(f"ideal length {word_count} words (+3)")
    elif 50 <= word_count < 120 or word_count > 1000:
        comp_score += 1
        comp_parts.append(f"length {word_count} words (+1)")
    if summary_found or certifications_found:
        comp_score += 2
        comp_parts.append("summary/certifications (+2)")
    comp_score = min(SCORE_WEIGHTS["completeness"], comp_score)
    comp_note = "Earned: " + (", ".join(comp_parts) if comp_parts else "none yet") + "."

    score_breakdown = {
        "technical_skills": ScoreComponent("Technical Skills", tech_score, SCORE_WEIGHTS["technical_skills"], tech_note),
        "soft_skills": ScoreComponent("Soft Skills", soft_score, SCORE_WEIGHTS["soft_skills"], soft_note),
        "education": ScoreComponent("Education", edu_score, SCORE_WEIGHTS["education"], edu_note),
        "projects": ScoreComponent("Projects", proj_score, SCORE_WEIGHTS["projects"], proj_note),
        "experience": ScoreComponent("Experience / Internships", exp_score, SCORE_WEIGHTS["experience"], exp_note),
        "completeness": ScoreComponent("Completeness & Structure", comp_score, SCORE_WEIGHTS["completeness"], comp_note),
    }
    total_score = sum(item.score for item in score_breakdown.values())
    rating = _get_rating_label(total_score)

    completeness_checklist = {
        "Contact Info (Email or Phone)": has_email or has_phone,
        "Professional / Portfolio Links": has_links,
        "Summary or Certifications": summary_found or certifications_found,
        "Education Section": education.found,
        "Technical Skills": tech_count > 0,
        "Soft Skills": soft_count > 0,
        "Projects Section": projects.found,
        "Experience / Internships": experience.found,
        "Readable Length (120–1000 words)": 120 <= word_count <= 1000,
    }

    # --- Evidence-based Strengths ---
    strengths: list[str] = []
    if tech_count >= 5:
        cat_count = len(skills_result.skills_by_category)
        strengths.append(
            f"Strong technical profile: {tech_count} technical skills identified across {cat_count} category group(s)."
        )
    elif tech_count >= 1:
        strengths.append(f"Identified {tech_count} technical skill(s) in the resume.")
    if soft_count >= 2:
        strengths.append(f"Includes {soft_count} soft skill(s) showing workplace readiness.")
    if education.found:
        strengths.append("Education background is clearly present.")
    if proj_score == SCORE_WEIGHTS["projects"]:
        strengths.append("Includes a detailed Projects section — very valuable for students and freshers.")
    if exp_score == SCORE_WEIGHTS["experience"]:
        strengths.append("Includes documented Experience or Internship details.")
    if has_links:
        strengths.append("Includes professional or portfolio links (e.g., GitHub or LinkedIn).")
    if 120 <= word_count <= 1000:
        strengths.append(f"Concise, readable length ({word_count} words).")

    # --- Missing Information & Actionable Suggestions ---
    missing_information: list[str] = []
    suggestions: list[str] = []

    if tech_count == 0:
        missing_information.append("No recognized technical skills found.")
        suggestions.append(
            "Add a dedicated 'Technical Skills' section listing the languages, tools, and frameworks you actually know."
        )
    elif tech_count < 5:
        suggestions.append(
            "Consider expanding your 'Technical Skills' section with any genuine languages, libraries, or tools you have practiced in coursework or projects."
        )

    if soft_count == 0:
        missing_information.append("No recognized soft skills listed.")
        suggestions.append(
            "Highlight genuine soft skills (such as Communication, Teamwork, or Problem Solving) in your summary or project bullets."
        )

    if not education.found:
        missing_information.append("No Education section or degree details detected.")
        suggestions.append(
            "Add an 'Education' section with your degree, branch/major, college name, and graduation year."
        )

    if not projects.found:
        missing_information.append("No Projects section detected.")
        suggestions.append(
            "Add 2–3 academic or personal projects explaining what you built, the tools you used, and the outcome."
        )
    elif proj_score < SCORE_WEIGHTS["projects"]:
        suggestions.append(
            "Expand your Projects section with concise bullet points describing your role, tech stack, and key results."
        )

    if not experience.found:
        missing_information.append("No Experience or Internship section detected.")
        suggestions.append(
            "If you are a student or fresher without formal work experience, include internships, open-source contributions, hackathons, or lab work — or keep focusing on strong projects."
        )

    if not (has_email or has_phone):
        missing_information.append("No email address or phone number detected.")
        suggestions.append("Include a clear email address and phone number at the top of your resume.")

    if not has_links:
        missing_information.append("No GitHub, LinkedIn, or portfolio link detected.")
        suggestions.append("Add links to your GitHub profile, LinkedIn, or project portfolio so recruiters can verify your work.")

    if not (summary_found or certifications_found):
        missing_information.append("No Career Summary/Objective or Certifications section detected.")
        suggestions.append("Adding a short 2-line career objective or relevant course certifications can boost completeness.")

    if word_count < 120:
        suggestions.append(
            f"Your resume appears short ({word_count} words). Adding concise project descriptions and skill details helps reviewers understand your strengths."
        )
    elif word_count > 1000:
        suggestions.append(
            f"Your resume is fairly long ({word_count} words). For entry-level roles, trimming to a focused 1-page layout is usually easier to scan."
        )

    return ResumeAnalysisResult(
        score_label=SCORE_LABEL,
        total_score=total_score,
        rating=rating,
        word_count=word_count,
        skills=skills_result,
        education=education,
        projects=projects,
        experience=experience,
        summary_found=summary_found,
        certifications_found=certifications_found,
        has_email=has_email,
        has_phone=has_phone,
        has_links=has_links,
        completeness_checklist=completeness_checklist,
        score_breakdown=score_breakdown,
        strengths=strengths,
        missing_information=missing_information,
        suggestions=suggestions,
    )
