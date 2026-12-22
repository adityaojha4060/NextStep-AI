# ==============================================================================
# NextStep AI — Personalized Job Recommendation System
# (modules/recommendation.py)
# ==============================================================================
# Phase 6: Personalized Job Recommendation Engine
#
# Purpose:
#   - Build student-friendly, personalized job recommendations from Phase 5's
#     transparent job matching results (never random!).
#   - Highlight the Top 5 recommended jobs and a clear Career Direction.
#   - Group unique recommendations (zero duplicates across groups!) into:
#       1. Best Matches (65%+ match)
#       2. Jobs Worth Exploring (35%–64.9% match)
#       3. Beginner-Friendly Opportunities (remaining Internship / Fresher roles
#          with at least 10% relevance)
#   - Provide encouraging, honest messages for empty or minimal-skill resumes.
#
# Note:
#   Full prioritized skill-gap analysis and learning roadmaps belong to Phase 7.
#   This module uses only our local sample dataset (data/jobs.json) and skills
#   taxonomy (data/skills.json) with zero external APIs or random picks.
# ==============================================================================

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from modules.job_matcher import JobMatchResult, JobMatchingSummary, match_analysis_to_jobs
from modules.resume_analyzer import ResumeAnalysisResult, analyze_resume
from modules.skill_extractor import load_skills_data


# --- Deterministic Recommendation Thresholds ---
TOP_RECOMMENDATION_LIMIT = 5
GROUP_ITEM_LIMIT = 4

BEST_MATCH_THRESHOLD = 65.0
EXPLORE_MIN_THRESHOLD = 35.0
BEGINNER_MIN_THRESHOLD = 10.0

BEGINNER_TECH_SKILL_LIMIT = 3

RECOMMENDATION_DISCLAIMER = (
    "Recommendations are based on NextStep AI's sample entry-level job dataset "
    "and transparent matching scores — they are career guidance, not job guarantees."
)


@dataclass
class JobRecommendation:
    """Represents one personalized job recommendation for a student."""

    job_id: str
    title: str
    category: str
    group: str  # "Best Matches", "Jobs Worth Exploring", or "Beginner-Friendly Opportunities"
    experience_level: str
    education: str
    description: str
    match_percentage: float
    why_recommended: str
    matching_skills: list[str] = field(default_factory=list)
    missing_skills: list[str] = field(default_factory=list)
    preferred_skills_found: list[str] = field(default_factory=list)
    is_beginner_role: bool = False


@dataclass
class RecommendationReport:
    """Complete Phase 6 recommendation output returned to the UI or tests."""

    has_resume_text: bool
    has_suitable_matches: bool
    is_beginner_profile: bool
    career_direction: str
    career_direction_reason: str
    guidance_message: str
    disclaimer: str
    top_recommendations: list[JobRecommendation] = field(default_factory=list)
    best_matches: list[JobRecommendation] = field(default_factory=list)
    worth_exploring: list[JobRecommendation] = field(default_factory=list)
    beginner_friendly: list[JobRecommendation] = field(default_factory=list)


def is_beginner_friendly_role(experience_level: str) -> bool:
    """Return True if a role is explicitly an Internship or Fresher (0 years) role."""
    label = (experience_level or "").lower()
    return any(keyword in label for keyword in ("internship", "fresher", "0 years"))


def _build_why_recommended(match: JobMatchResult, group: str, beginner_role: bool) -> str:
    """Write a clear, student-friendly explanation grounded only in real data."""
    req_matched = len(match.matching_required_skills)
    req_total = req_matched + len(match.missing_required_skills)
    parts: list[str] = []

    if group == "Best Matches":
        parts.append(
            f"Strong fit at {match.match_percentage:.1f}%: you already match "
            f"{req_matched} of {req_total} required technical skill(s)"
        )
    elif group == "Jobs Worth Exploring":
        parts.append(
            f"Promising adjacent option at {match.match_percentage:.1f}%: matches "
            f"{req_matched} of {req_total} required skill(s)"
        )
    else:
        parts.append(
            f"Accessible starter role ({match.experience_level}) at {match.match_percentage:.1f}%: "
            f"you currently match {req_matched} of {req_total} required skill(s)"
        )

    if match.matching_required_skills:
        preview = ", ".join(match.matching_required_skills[:3])
        parts[-1] += f" including {preview}"
    parts[-1] += "."

    if match.matching_preferred_skills:
        pref_preview = ", ".join(match.matching_preferred_skills[:2])
        parts.append(f"Bonus: you also have preferred skill(s) like {pref_preview}.")

    if match.missing_required_skills:
        miss_preview = ", ".join(match.matching_required_skills[:0] + match.missing_required_skills[:2])
        parts.append(f"To improve your fit, focus on {miss_preview}.")
    else:
        parts.append("You meet every listed required technical skill for this sample role.")

    if beginner_role and group != "Beginner-Friendly Opportunities":
        parts.append(f"Suitable for students/freshers ({match.experience_level}).")

    return " ".join(parts)


def _to_recommendation(match: JobMatchResult, group: str) -> JobRecommendation:
    """Convert a JobMatchResult into a structured JobRecommendation."""
    beginner_role = is_beginner_friendly_role(match.experience_level)
    return JobRecommendation(
        job_id=match.job_id,
        title=match.title,
        category=match.category,
        group=group,
        experience_level=match.experience_level,
        education=match.education,
        description=match.description,
        match_percentage=match.match_percentage,
        why_recommended=_build_why_recommended(match, group, beginner_role),
        matching_skills=list(match.matching_skills),
        missing_skills=list(match.missing_required_skills),
        preferred_skills_found=list(match.matching_preferred_skills),
        is_beginner_role=beginner_role,
    )


def _determine_career_direction(
    top_matches: list[JobMatchResult],
    skills_data: dict | None = None,
) -> tuple[str, str]:
    """Deterministically infer a student-friendly career direction from top matches."""
    if not top_matches:
        return (
            "Explore Foundational IT & Software Skills",
            "Not enough matching skills were found yet to point toward a single specialization.",
        )

    # Sum match percentages per category across the top 5 roles
    category_scores: dict[str, float] = defaultdict(float)
    category_best_job: dict[str, JobMatchResult] = {}

    for match in top_matches:
        category_scores[match.category] += match.match_percentage
        if (
            match.category not in category_best_job
            or match.match_percentage > category_best_job[match.category].match_percentage
        ):
            category_best_job[match.category] = match

    ranked_categories = sorted(
        category_scores.items(),
        key=lambda item: (-category_best_job[item[0]].match_percentage, -item[1], item[0]),
    )

    primary_cat = ranked_categories[0][0]
    primary_job = category_best_job[primary_cat]

    direction = primary_cat
    if len(ranked_categories) >= 2:
        secondary_cat = ranked_categories[1][0]
        secondary_best = category_best_job[secondary_cat].match_percentage
        if primary_job.match_percentage - secondary_best <= 15.0 and secondary_best >= EXPLORE_MIN_THRESHOLD:
            direction = f"{primary_cat} (with overlap in {secondary_cat})"

    reason = (
        f"Your strongest alignment is with {primary_job.title} ({primary_job.match_percentage:.1f}% match) "
        f"under the {primary_cat} track."
    )
    if primary_job.matching_required_skills:
        reason += (
            f" Key supporting skills found in your resume: "
            f"{', '.join(primary_job.matching_required_skills[:4])}."
        )

    # Mention core role foundation from skills.json if available
    if skills_data:
        role_map = skills_data.get("role_specific_skills", {})
        role_core = role_map.get(primary_cat, [])
        if role_core and primary_job.missing_required_skills:
            reason += (
                f" Strengthening {', '.join(primary_job.missing_required_skills[:2])} "
                "can widen your options in this direction."
            )

    return direction, reason


def generate_recommendations(
    analysis: ResumeAnalysisResult,
    match_summary: JobMatchingSummary,
    skills_data: dict | None = None,
) -> RecommendationReport:
    """Create personalized, duplicate-free job recommendations for a student.

    Args:
        analysis: Phase 4 ResumeAnalysisResult.
        match_summary: Phase 5 JobMatchingSummary (already sorted highest to lowest).
        skills_data: Optional pre-loaded data/skills.json dictionary.

    Returns:
        RecommendationReport containing Top 5 recommendations, career direction,
        and 3 non-overlapping groups.
    """
    if not match_summary.has_resume_text or not match_summary.matches:
        return RecommendationReport(
            has_resume_text=False,
            has_suitable_matches=False,
            is_beginner_profile=True,
            career_direction="Undetermined (No Resume Text)",
            career_direction_reason="Upload a readable PDF or DOCX resume to receive personalized recommendations.",
            guidance_message="No readable resume text was available to generate job recommendations.",
            disclaimer=RECOMMENDATION_DISCLAIMER,
        )

    taxonomy = skills_data if skills_data is not None else load_skills_data()
    tech_skill_count = len(analysis.skills.technical_skills)
    is_beginner = tech_skill_count <= BEGINNER_TECH_SKILL_LIMIT

    # Keep only unique jobs sorted by highest match (safety against any duplicate input)
    seen_input_ids: set[str] = set()
    ordered_matches: list[JobMatchResult] = []
    for match in sorted(
        match_summary.matches,
        key=lambda m: (
            -m.match_percentage,
            -len(m.matching_required_skills),
            len(m.missing_required_skills),
            m.title,
        ),
    ):
        if match.job_id in seen_input_ids:
            continue
        seen_input_ids.add(match.job_id)
        ordered_matches.append(match)

    # Filter to roles with at least minimal meaningful relevance (10%+)
    qualifying = [m for m in ordered_matches if m.match_percentage >= BEGINNER_MIN_THRESHOLD]

    if not qualifying:
        return RecommendationReport(
            has_resume_text=True,
            has_suitable_matches=False,
            is_beginner_profile=True,
            career_direction="Build Core Technical Foundations",
            career_direction_reason=(
                "No sample jobs reached the minimum 10% relevance threshold because very few "
                "job-matching technical or soft skills were detected."
            ),
            guidance_message=(
                "Your resume currently shows very few recognized skills matching our sample roles. "
                "Try adding genuine technical skills, coursework tools, or academic projects you have "
                "worked on, then re-run the analysis."
            ),
            disclaimer=RECOMMENDATION_DISCLAIMER,
        )

    # Determine unique group assignment for every qualifying job (zero duplicates across groups!)
    used_ids: set[str] = set()
    best_matches: list[JobRecommendation] = []
    worth_exploring: list[JobRecommendation] = []
    beginner_friendly: list[JobRecommendation] = []
    id_to_group: dict[str, str] = {}

    # 1. Best Matches (65%+)
    for match in qualifying:
        if len(best_matches) >= GROUP_ITEM_LIMIT:
            break
        if match.match_percentage >= BEST_MATCH_THRESHOLD:
            rec = _to_recommendation(match, "Best Matches")
            best_matches.append(rec)
            used_ids.add(match.job_id)
            id_to_group[match.job_id] = "Best Matches"

    # 2. Jobs Worth Exploring (35%–64.9%)
    for match in qualifying:
        if len(worth_exploring) >= GROUP_ITEM_LIMIT:
            break
        if match.job_id in used_ids:
            continue
        if match.match_percentage >= EXPLORE_MIN_THRESHOLD:
            rec = _to_recommendation(match, "Jobs Worth Exploring")
            worth_exploring.append(rec)
            used_ids.add(match.job_id)
            id_to_group[match.job_id] = "Jobs Worth Exploring"

    # 3. Beginner-Friendly Opportunities (remaining Internship/Fresher roles >= 10%)
    for match in qualifying:
        if len(beginner_friendly) >= GROUP_ITEM_LIMIT:
            break
        if match.job_id in used_ids:
            continue
        if is_beginner_friendly_role(match.experience_level):
            rec = _to_recommendation(match, "Beginner-Friendly Opportunities")
            beginner_friendly.append(rec)
            used_ids.add(match.job_id)
            id_to_group[match.job_id] = "Beginner-Friendly Opportunities"

    # Top 5 recommended jobs overall (unique, highest match first, reusing assigned group label)
    top_raw = qualifying[:TOP_RECOMMENDATION_LIMIT]
    top_recommendations: list[JobRecommendation] = []
    for match in top_raw:
        if match.job_id in id_to_group:
            group_label = id_to_group[match.job_id]
        elif match.match_percentage >= BEST_MATCH_THRESHOLD:
            group_label = "Best Matches"
        elif match.match_percentage >= EXPLORE_MIN_THRESHOLD:
            group_label = "Jobs Worth Exploring"
        else:
            group_label = "Beginner-Friendly Opportunities"
        top_recommendations.append(_to_recommendation(match, group_label))

    career_direction, direction_reason = _determine_career_direction(top_raw, skills_data=taxonomy)

    # Encouraging, student-friendly guidance message tailored to profile strength
    if is_beginner or (not best_matches and not worth_exploring):
        guidance_message = (
            f"Your resume currently shows {tech_skill_count} recognized technical skill(s). "
            "That's completely normal when starting out! We prioritized Beginner-Friendly "
            "internships and fresher roles so you can see realistic entry points and which "
            "skills to practice next."
        )
    elif not best_matches:
        guidance_message = (
            "No sample role crossed the 65% Best Match threshold yet, so we highlighted "
            "strong adjacent roles to explore and accessible internship/fresher paths."
        )
    else:
        guidance_message = (
            f"Found {len(best_matches)} strong Best Match role(s) tailored to your current skills, "
            "alongside adjacent roles worth exploring and beginner-friendly opportunities."
        )

    return RecommendationReport(
        has_resume_text=True,
        has_suitable_matches=True,
        is_beginner_profile=is_beginner,
        career_direction=career_direction,
        career_direction_reason=direction_reason,
        guidance_message=guidance_message,
        disclaimer=RECOMMENDATION_DISCLAIMER,
        top_recommendations=top_recommendations,
        best_matches=best_matches,
        worth_exploring=worth_exploring,
        beginner_friendly=beginner_friendly,
    )


def recommend_jobs_from_resume(
    resume_text: str,
    jobs: list[dict] | None = None,
    skills_data: dict | None = None,
) -> RecommendationReport:
    """Convenience helper: analyze -> match -> recommend directly from resume text."""
    taxonomy = skills_data if skills_data is not None else load_skills_data()
    analysis = analyze_resume(resume_text, skills_data=taxonomy)
    match_summary = match_analysis_to_jobs(resume_text, analysis, jobs=jobs)
    return generate_recommendations(analysis, match_summary, skills_data=taxonomy)
