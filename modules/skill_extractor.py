# ==============================================================================
# NextStep AI — Skill Extractor Module (modules/skill_extractor.py)
# ==============================================================================
# Phase 4: Resume Analysis Engine
#
# Purpose:
#   - Load canonical technical skills, soft skills, and aliases from data/skills.json.
#   - Identify skills that genuinely appear in extracted resume text.
#   - Recognize common skill aliases (e.g., JS -> JavaScript, ML -> Machine Learning,
#     NLP -> Natural Language Processing).
#   - Avoid common false positives (e.g., matching "Java" inside "JavaScript",
#     or matching the letters "c"/"r" inside ordinary English words).
#   - Never invent skills that are not present in the resume text.
# ==============================================================================

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
import re


DEFAULT_SKILLS_PATH = Path(__file__).resolve().parent.parent / "data" / "skills.json"

# Very short skill names that must match UPPERCASE standalone tokens only,
# so ordinary words or lowercase letters never trigger false matches.
UPPERCASE_ONLY_SKILLS = {"C", "R"}

# Aliases that could collide with normal resume terms in certain phrases
# (for example, "CV" commonly means "Curriculum Vitae" rather than "Computer Vision").
CONTEXT_SENSITIVE_ALIASES = {"cv"}


@dataclass
class SkillExtractionResult:
    """Stores skills extracted truthfully from a resume's text."""

    technical_skills: list[str] = field(default_factory=list)
    soft_skills: list[str] = field(default_factory=list)
    skills_by_category: dict[str, list[str]] = field(default_factory=dict)
    matched_aliases: dict[str, str] = field(default_factory=dict)

    @property
    def all_skills(self) -> list[str]:
        """Return a combined sorted list of technical and soft skills."""
        return sorted(set(self.technical_skills) | set(self.soft_skills))


def load_skills_data(skills_path: Path | None = None) -> dict:
    """Load the skill taxonomy JSON file from disk."""
    target_path = Path(skills_path) if skills_path else DEFAULT_SKILLS_PATH
    with target_path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _build_token_pattern(term: str, case_sensitive: bool = False) -> re.Pattern[str]:
    """Build a safe regex that matches a skill as a standalone term.

    Using custom lookbehind/lookahead boundaries lets skills with symbols
    such as 'C++', 'CI/CD', or 'Next.js' match accurately while preventing
    'Java' from matching inside 'JavaScript' or 'Git' inside 'GitHub'.
    """
    escaped = re.escape(term)
    # Allow spaces or hyphens between multi-word terms where natural
    escaped = escaped.replace(r"\ ", r"[\s]+")

    pattern = rf"(?<![A-Za-z0-9_+#]){escaped}(?![A-Za-z0-9_+#])"
    flags = 0 if case_sensitive else re.IGNORECASE
    return re.compile(pattern, flags)


def _looks_like_curriculum_vitae_cv(text: str, match: re.Match[str]) -> bool:
    """Return True if a 'CV' match likely means Curriculum Vitae, not Computer Vision."""
    start, end = match.span()
    matched_token = match.group(0)
    # Lowercase "cv" is almost never Computer Vision unless explicitly near ML/OpenCV
    if matched_token != "CV":
        return True

    window_start = max(0, start - 30)
    window_end = min(len(text), end + 30)
    surrounding = text[window_start:window_end].lower()

    resume_hints = ("resume", "curriculum", "vitae", "download", "attached", "updated")
    vision_hints = ("opencv", "image", "vision", "cnn", "yolo", "detection", "nlp", "ml", "ai")

    if any(hint in surrounding for hint in resume_hints):
        return True
    if not any(hint in surrounding for hint in vision_hints):
        return True
    return False


def extract_skills(
    resume_text: str,
    skills_data: dict | None = None,
) -> SkillExtractionResult:
    """Extract canonical technical and soft skills from resume text.

    Args:
        resume_text: Cleaned plain text extracted from a resume.
        skills_data: Optional pre-loaded skills dictionary (from data/skills.json).

    Returns:
        SkillExtractionResult containing deduplicated canonical skills,
        category groupings, and any aliases that were recognized.
    """
    if not resume_text or not resume_text.strip():
        return SkillExtractionResult()

    taxonomy = skills_data if skills_data is not None else load_skills_data()
    tech_groups: dict[str, list[str]] = taxonomy.get("technical_skills", {})
    soft_list: list[str] = taxonomy.get("soft_skills", [])
    aliases: dict[str, str] = taxonomy.get("skill_aliases", {})

    # Map every canonical technical skill -> its category name
    skill_to_category: dict[str, str] = {}
    for category_name, items in tech_groups.items():
        for skill in items:
            skill_to_category[skill] = category_name

    soft_set = set(soft_list)
    found_technical: set[str] = set()
    found_soft: set[str] = set()
    matched_aliases: dict[str, str] = {}

    # 1. Check canonical technical skills
    for skill in skill_to_category:
        if skill in UPPERCASE_ONLY_SKILLS:
            # Match uppercase 'C' or 'R' strictly, avoiding initials like "C." or "R."
            pattern = re.compile(
                rf"(?<![A-Za-z0-9_+#/\.]){re.escape(skill)}(?![A-Za-z0-9_+#/\.])"
            )
            if pattern.search(resume_text):
                # Extra safeguard for single-letter "C": avoid matching "C" in "Grade C" or "C -"
                # Wait: accept if it appears near a skill separator (comma/colon/pipe/newline)
                # or inside a Skills line.
                safe_match = False
                for m in pattern.finditer(resume_text):
                    s, e = m.span()
                    before = resume_text[max(0, s - 2):s]
                    after = resume_text[e:min(len(resume_text), e + 2)]
                    if any(ch in before + after for ch in (",", ";", "|", ":", "\n", "(", ")")):
                        safe_match = True
                        break
                    # Also allow "C and C++" style phrasing
                    if re.search(r"\band\s*$", resume_text[max(0, s - 6):s], re.IGNORECASE) or re.search(
                        r"^\s*and\b", resume_text[e:min(len(resume_text), e + 6)], re.IGNORECASE
                    ):
                        safe_match = True
                        break
                if safe_match:
                    found_technical.add(skill)
        else:
            pattern = _build_token_pattern(skill, case_sensitive=False)
            if pattern.search(resume_text):
                found_technical.add(skill)

    # 2. Check canonical soft skills
    for skill in soft_list:
        pattern = _build_token_pattern(skill, case_sensitive=False)
        if pattern.search(resume_text):
            found_soft.add(skill)

    # 3. Check recognized aliases (e.g., JS -> JavaScript, ML -> Machine Learning)
    for alias, canonical in aliases.items():
        # Skip if canonical skill was already directly matched by its full name
        if canonical in found_technical or canonical in found_soft:
            continue

        pattern = _build_token_pattern(alias, case_sensitive=False)
        matches = list(pattern.finditer(resume_text))
        if not matches:
            continue

        # Apply extra safety check for ambiguous aliases like "cv"
        if alias.lower() in CONTEXT_SENSITIVE_ALIASES:
            if all(_looks_like_curriculum_vitae_cv(resume_text, m) for m in matches):
                continue

        # Record the exact display form found in the resume text
        matched_display = matches[0].group(0)
        if canonical in skill_to_category:
            found_technical.add(canonical)
            matched_aliases[matched_display] = canonical
        elif canonical in soft_set:
            found_soft.add(canonical)
            matched_aliases[matched_display] = canonical

    # Group matched technical skills back under their taxonomy category
    skills_by_category: dict[str, list[str]] = {}
    for skill in sorted(found_technical):
        cat = skill_to_category[skill]
        skills_by_category.setdefault(cat, []).append(skill)

    return SkillExtractionResult(
        technical_skills=sorted(found_technical),
        soft_skills=sorted(found_soft),
        skills_by_category=skills_by_category,
        matched_aliases=dict(sorted(matched_aliases.items())),
    )


def format_category_label(category_key: str) -> str:
    """Turn a snake_case taxonomy key into a neat UI label."""
    custom_labels = {
        "ai_ml_nlp": "AI / ML / NLP",
        "data_analytics_bi": "Data Analytics & BI",
        "web_backend_apis": "Backend & APIs",
        "web_frontend": "Frontend Web",
        "cloud_devops": "Cloud & DevOps",
        "testing_qa": "Testing & QA",
        "tools_and_vcs": "Tools & Version Control",
        "ui_ux_design": "UI/UX Design",
    }
    if category_key in custom_labels:
        return custom_labels[category_key]
    return category_key.replace("_", " ").title()
