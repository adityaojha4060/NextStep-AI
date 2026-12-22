# ==============================================================================
# NextStep AI — Job Matching Engine (modules/job_matcher.py)
# ==============================================================================
# Phase 5: Semantic Job Matching Engine (Local TF-IDF + Canonical Skill Match)
#
# Purpose:
#   - Load sample entry-level job profiles from data/jobs.json.
#   - Compare a candidate's analyzed resume against every job profile using:
#       * Required technical skills (55%)
#       * Preferred technical skills (20%)
#       * Soft skills (10%)
#       * Resume-to-job description TF-IDF cosine relevance (15%)
#   - Produce transparent, explainable match percentages and rank jobs highest
#     to lowest.
#   - Reuse Phase 4's skill extractor so aliases (JS -> JavaScript, ML ->
#     Machine Learning) work consistently and false matches (Java vs JavaScript)
#     are prevented.
#
# Privacy & Honesty Note:
#   - Runs 100% locally with zero paid APIs and zero heavy AI model downloads.
#   - Uses Python's standard library for smooth TF-IDF cosine similarity.
#   - Match percentages are transparent NextStep AI estimates, NOT official
#     employer ATS scores and NOT guarantees of employment.
#   - Note: A clean `compute_text_relevance()` function makes it easy to upgrade
#     to neural Sentence Transformer embeddings later if approved.
# ==============================================================================

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
import json
import math
from pathlib import Path
import re

from modules.resume_analyzer import ResumeAnalysisResult, analyze_resume


DEFAULT_JOBS_PATH = Path(__file__).resolve().parent.parent / "data" / "jobs.json"

# Transparent scoring weights (must sum to 100.0)
MATCH_WEIGHTS = {
    "required_skills": 55.0,
    "preferred_skills": 20.0,
    "soft_skills": 10.0,
    "text_relevance": 15.0,
}

MATCH_DISCLAIMER = (
    "NextStep AI Job Match Score (transparent local estimate — "
    "not an employer ATS score or guarantee of employment)"
)

# Common English filler words excluded from TF-IDF text relevance
STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "for", "from",
    "has", "have", "in", "into", "is", "it", "its", "of", "on", "or", "our",
    "such", "that", "the", "their", "this", "to", "use", "using", "we", "will",
    "with", "work", "working", "you", "your", "build", "help", "support",
    "assist", "basic", "basics", "clean", "clear", "role", "team", "teams",
    "new", "across", "while", "during", "including", "related", "field",
}

# Token pattern keeps meaningful tech terms intact (e.g., "c++", "node.js", "ci/cd")
# while keeping "java" and "javascript" completely separate tokens.
TOKEN_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9+#./-]*")


@dataclass
class JobMatchResult:
    """Stores the full transparent match calculation for a single job."""

    job_id: str
    title: str
    category: str
    description: str
    experience_level: str
    education: str
    responsibilities: list[str]
    match_percentage: float
    matching_required_skills: list[str] = field(default_factory=list)
    missing_required_skills: list[str] = field(default_factory=list)
    matching_preferred_skills: list[str] = field(default_factory=list)
    missing_preferred_skills: list[str] = field(default_factory=list)
    matching_soft_skills: list[str] = field(default_factory=list)
    missing_soft_skills: list[str] = field(default_factory=list)
    text_relevance_raw: float = 0.0  # 0.0 to 1.0 cosine similarity
    score_breakdown: dict[str, float] = field(default_factory=dict)
    explanation: str = ""

    @property
    def matching_skills(self) -> list[str]:
        """Combined unique list of all matched technical and soft skills."""
        return sorted(
            set(self.matching_required_skills)
            | set(self.matching_preferred_skills)
            | set(self.matching_soft_skills)
        )


@dataclass
class JobMatchingSummary:
    """Wrapper returned when matching one resume against the whole job dataset."""

    has_resume_text: bool
    disclaimer: str
    total_jobs_evaluated: int
    message: str
    matches: list[JobMatchResult] = field(default_factory=list)


def load_jobs_data(jobs_path: Path | None = None) -> list[dict]:
    """Load the structured sample job dataset from data/jobs.json."""
    target_path = Path(jobs_path) if jobs_path else DEFAULT_JOBS_PATH
    with target_path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _tokenize_for_tfidf(text: str) -> list[str]:
    """Split text into lowercase tokens, removing punctuation tails & stop words."""
    if not text:
        return []
    tokens: list[str] = []
    for raw in TOKEN_PATTERN.findall(text.lower()):
        cleaned = raw.strip(".-/")
        if not cleaned or cleaned in STOP_WORDS:
            continue
        # Ignore isolated 1-char noise tokens (except single-letter techs c/r handled by skill match)
        if len(cleaned) == 1 and cleaned not in {"c", "r"}:
            continue
        tokens.append(cleaned)
    return tokens


def _build_job_document_text(job: dict) -> str:
    """Combine a job's descriptive text fields into one searchable document."""
    parts = [
        job.get("title", ""),
        job.get("category", ""),
        job.get("description", ""),
        " ".join(job.get("responsibilities", [])),
        " ".join(job.get("required_skills", [])),
        " ".join(job.get("preferred_skills", [])),
        " ".join(job.get("soft_skills", [])),
    ]
    return " ".join(parts)


def _compute_idf(tokenized_docs: list[list[str]]) -> dict[str, float]:
    """Compute smooth Inverse Document Frequency (IDF) across all job documents."""
    num_docs = len(tokenized_docs)
    doc_freq: Counter[str] = Counter()
    for tokens in tokenized_docs:
        for unique_token in set(tokens):
            doc_freq[unique_token] += 1

    return {
        token: math.log((num_docs + 1) / (df + 1)) + 1.0
        for token, df in doc_freq.items()
    }


def _to_tfidf_vector(tokens: list[str], idf: dict[str, float]) -> dict[str, float]:
    """Convert a list of tokens into a TF-IDF weight dictionary."""
    if not tokens:
        return {}
    counts = Counter(tokens)
    total = len(tokens)
    return {
        token: (count / total) * idf.get(token, 1.0)
        for token, count in counts.items()
    }


def _cosine_similarity(vec_a: dict[str, float], vec_b: dict[str, float]) -> float:
    """Compute cosine similarity between two sparse vectors (returns 0.0 to 1.0)."""
    if not vec_a or not vec_b:
        return 0.0

    # Iterate over the smaller dict for speed
    if len(vec_a) > len(vec_b):
        vec_a, vec_b = vec_b, vec_a

    dot_product = sum(weight * vec_b.get(term, 0.0) for term, weight in vec_a.items())
    norm_a = math.sqrt(sum(weight * weight for weight in vec_a.values()))
    norm_b = math.sqrt(sum(weight * weight for weight in vec_b.values()))

    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return max(0.0, min(1.0, dot_product / (norm_a * norm_b)))


def _build_explanation(
    job_title: str,
    match_pct: float,
    matched_req: list[str],
    total_req: int,
    missing_req: list[str],
    matched_pref: list[str],
    matched_soft: list[str],
) -> str:
    """Generate a concise, factual explanation for a job match score."""
    parts = [f"Matches {len(matched_req)} of {total_req} required technical skill(s)"]
    if matched_req:
        shown = ", ".join(matched_req[:4])
        extra = f" (+{len(matched_req) - 4} more)" if len(matched_req) > 4 else ""
        parts[0] += f" ({shown}{extra})"

    if matched_pref:
        parts.append(f"{len(matched_pref)} preferred skill(s) found")

    if matched_soft:
        parts.append(f"{len(matched_soft)} soft skill(s) aligned")

    summary = "; ".join(parts) + "."

    if missing_req:
        top_missing = ", ".join(missing_req[:3])
        extra_missing = f" and {len(missing_req) - 3} more" if len(missing_req) > 3 else ""
        summary += f" Key missing required skill(s): {top_missing}{extra_missing}."
    elif match_pct >= 75:
        summary += f" Strong baseline alignment for {job_title}."

    return summary


def _safe_ratio(matched_count: int, total_count: int) -> float:
    """Return matched_count / total_count safely (0.0 if total_count is 0)."""
    if total_count <= 0:
        return 0.0
    return matched_count / total_count


def match_analysis_to_jobs(
    resume_text: str,
    analysis: ResumeAnalysisResult,
    jobs: list[dict] | None = None,
) -> JobMatchingSummary:
    """Match an already-analyzed resume against every job in data/jobs.json.

    Args:
        resume_text: Cleaned extracted resume text (used for TF-IDF relevance).
        analysis: Output from modules.resume_analyzer.analyze_resume().
        jobs: Optional pre-loaded list of job dictionaries from data/jobs.json.

    Returns:
        JobMatchingSummary with all jobs ranked from highest to lowest match %.
    """
    job_list = jobs if jobs is not None else load_jobs_data()

    if not resume_text or not resume_text.strip():
        return JobMatchingSummary(
            has_resume_text=False,
            disclaimer=MATCH_DISCLAIMER,
            total_jobs_evaluated=len(job_list),
            message="No readable resume text was provided. Upload a valid PDF or DOCX resume to see job matches.",
            matches=[],
        )

    # Canonical skill sets from Phase 4 (prevents false matches like Java vs JavaScript)
    candidate_tech = set(analysis.skills.technical_skills)
    candidate_soft = set(analysis.skills.soft_skills)

    # Prepare TF-IDF corpus across all job descriptions + resume text
    job_tokens_list = [_tokenize_for_tfidf(_build_job_document_text(job)) for job in job_list]
    resume_tokens = _tokenize_for_tfidf(resume_text)
    idf = _compute_idf(job_tokens_list)
    resume_vector = _to_tfidf_vector(resume_tokens, idf)

    results: list[JobMatchResult] = []
    for job, job_tokens in zip(job_list, job_tokens_list):
        req_skills = job.get("required_skills", [])
        pref_skills = job.get("preferred_skills", [])
        soft_skills = job.get("soft_skills", [])

        # Exact canonical membership checks
        matched_req = sorted(skill for skill in req_skills if skill in candidate_tech)
        missing_req = sorted(skill for skill in req_skills if skill not in candidate_tech)

        matched_pref = sorted(skill for skill in pref_skills if skill in candidate_tech)
        missing_pref = sorted(skill for skill in pref_skills if skill not in candidate_tech)

        matched_soft = sorted(skill for skill in soft_skills if skill in candidate_soft)
        missing_soft = sorted(skill for skill in soft_skills if skill not in candidate_soft)

        # Component scores (transparently weighted to sum to 100)
        req_score = _safe_ratio(len(matched_req), len(req_skills)) * MATCH_WEIGHTS["required_skills"]
        pref_score = _safe_ratio(len(matched_pref), len(pref_skills)) * MATCH_WEIGHTS["preferred_skills"]
        soft_score = _safe_ratio(len(matched_soft), len(soft_skills)) * MATCH_WEIGHTS["soft_skills"]

        job_vector = _to_tfidf_vector(job_tokens, idf)
        relevance_raw = _cosine_similarity(resume_vector, job_vector)
        relevance_score = relevance_raw * MATCH_WEIGHTS["text_relevance"]

        match_pct = round(
            max(0.0, min(100.0, req_score + pref_score + soft_score + relevance_score)),
            1,
        )

        explanation = _build_explanation(
            job_title=job.get("title", "this role"),
            match_pct=match_pct,
            matched_req=matched_req,
            total_req=len(req_skills),
            missing_req=missing_req,
            matched_pref=matched_pref,
            matched_soft=matched_soft,
        )

        results.append(
            JobMatchResult(
                job_id=job.get("job_id", ""),
                title=job.get("title", "Untitled Role"),
                category=job.get("category", "General"),
                description=job.get("description", ""),
                experience_level=job.get("experience_level", ""),
                education=job.get("education", ""),
                responsibilities=list(job.get("responsibilities", [])),
                match_percentage=match_pct,
                matching_required_skills=matched_req,
                missing_required_skills=missing_req,
                matching_preferred_skills=matched_pref,
                missing_preferred_skills=missing_pref,
                matching_soft_skills=matched_soft,
                missing_soft_skills=missing_soft,
                text_relevance_raw=round(relevance_raw, 4),
                score_breakdown={
                    "required_skills": round(req_score, 1),
                    "preferred_skills": round(pref_score, 1),
                    "soft_skills": round(soft_score, 1),
                    "text_relevance": round(relevance_score, 1),
                },
                explanation=explanation,
            )
        )

    # Sort highest match first; break ties by required skills matched, fewer missing, then title
    results.sort(
        key=lambda r: (
            -r.match_percentage,
            -len(r.matching_required_skills),
            len(r.missing_required_skills),
            r.title,
        )
    )

    return JobMatchingSummary(
        has_resume_text=True,
        disclaimer=MATCH_DISCLAIMER,
        total_jobs_evaluated=len(results),
        message=f"Ranked {len(results)} sample entry-level job profiles from data/jobs.json.",
        matches=results,
    )


def match_resume_to_jobs(
    resume_text: str,
    jobs: list[dict] | None = None,
    skills_data: dict | None = None,
) -> JobMatchingSummary:
    """Convenience helper: analyze resume text and match against all sample jobs."""
    analysis = analyze_resume(resume_text, skills_data=skills_data)
    return match_analysis_to_jobs(resume_text, analysis, jobs=jobs)
