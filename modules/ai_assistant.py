# ==============================================================================
# NextStep AI — Local AI Career Assistant (modules/ai_assistant.py)
# ==============================================================================
# Phase 8: Local Generative AI Integration via Ollama (llama3:latest)
#
# Purpose:
#   - Answer student questions about their resume analysis, job matches,
#     recommended roles, missing skills, and career improvement steps.
#   - Strictly connect ONLY to local Ollama hosts (localhost or 127.0.0.1).
#     External hosts are explicitly rejected to protect candidate privacy.
#   - Ground every prompt in real Phase 4–7 results while excluding raw email
#     addresses, phone numbers, and personal profile links.
#   - Handle missing package, disallowed hosts, stopped server, missing model,
#     timeouts, and empty/invalid responses cleanly without crashing.
#
# Privacy & Responsible AI Note:
#   - Never transmits resume content to external cloud APIs.
#   - Never invents skills, degrees, experience, projects, or achievements.
#   - Never claims scores are official ATS scores or guarantees employment.
# ==============================================================================

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any
from urllib.parse import urlparse

from modules.job_matcher import JobMatchingSummary
from modules.recommendation import RecommendationReport
from modules.resume_analyzer import ResumeAnalysisResult
from modules.skill_gap import SkillGapReport


# --- Local-Only Configuration Constants ---
DEFAULT_OLLAMA_HOST = "http://localhost:11434"
DEFAULT_MODEL = "llama3:latest"
DEFAULT_TIMEOUT_SECONDS = 60.0
MAX_HISTORY_MESSAGES = 6  # Keep at most the last 3 user/assistant turns
ALLOWED_LOCAL_HOSTNAMES = {"localhost", "127.0.0.1"}

SUGGESTED_QUESTIONS = [
    "Why were these top jobs recommended for me?",
    "Which missing skills should I learn first and why?",
    "How can I improve my resume score without inventing experience?",
    "How can I write clearer descriptions for my college projects?",
    "Suggest a realistic 4-week study plan based on my skill gaps.",
]

SYSTEM_PROMPT = (
    "You are the NextStep AI Career Assistant, helping college students, fresh graduates, "
    "and entry-level job seekers understand their local resume analysis.\n\n"
    "STRICT GROUNDING & HONESTY RULES:\n"
    "1. Base every claim about the candidate strictly on the VERIFIED ANALYSIS CONTEXT provided.\n"
    "2. Never invent, assume, or exaggerate skills, degrees, internships, experience, projects, "
    "certifications, metrics, or achievements that are not explicitly listed in the context.\n"
    "3. If a section or detail is missing from the context, state clearly that it was not detected.\n"
    "4. Never claim the resume quality score or job match percentage is an official employer ATS score.\n"
    "5. Never guarantee job placement, interviews, or employment.\n"
    "6. Give clear, concise, encouraging, beginner-friendly advice formatted with short bullets."
)

# Defensive scrubbers to ensure accidental contact data never enters LLM prompts
_EMAIL_SCRUB = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_SCRUB = re.compile(
    r"(?:\+?\d{1,3}[\s-]+)?(?:\d{5}[\s-]\d{5}|\(?\d{3}\)?[\s-]\d{3}[\s-]\d{4}|\d{10})\b"
)


@dataclass
class OllamaStatus:
    """Represents the availability of the local Ollama server and target model."""

    available: bool
    model_ready: bool
    host: str
    model: str
    status: str  # "ready", "model_missing", "unavailable", "package_missing", "disallowed_host"
    message: str
    available_models: list[str] = field(default_factory=list)


@dataclass
class AssistantResponse:
    """Structured reply returned by ask_career_assistant()."""

    success: bool
    status: str  # "ok", "empty_question", "disallowed_host", "package_missing",
                 # "unavailable", "model_missing", "timeout", "empty_response", "error"
    answer: str = ""
    model: str = DEFAULT_MODEL
    error_message: str = ""


def is_local_ollama_host(host: str) -> bool:
    """Return True strictly when host uses http and points to localhost or 127.0.0.1.

    Rejects external domains, LAN/public IPs, embedded credentials, and non-http schemes.
    """
    if not host or not isinstance(host, str):
        return False
    parsed = urlparse(host.strip())
    if parsed.scheme != "http":
        return False
    if parsed.username is not None or parsed.password is not None:
        return False
    hostname = (parsed.hostname or "").lower()
    return hostname in ALLOWED_LOCAL_HOSTNAMES


def _import_ollama_module() -> Any | None:
    """Import the ollama package lazily so offline checks degrade gracefully."""
    try:
        import ollama  # type: ignore import-not-found
        return ollama
    except ImportError:
        return None


def _extract_model_names(list_response: Any) -> list[str]:
    """Read local model names safely across ollama Python client versions."""
    models_raw: Any = None
    if isinstance(list_response, dict):
        models_raw = list_response.get("models", [])
    elif hasattr(list_response, "models"):
        models_raw = getattr(list_response, "models")
    else:
        return []

    names: list[str] = []
    for entry in models_raw or []:
        name = None
        if isinstance(entry, dict):
            name = entry.get("model") or entry.get("name")
        else:
            name = getattr(entry, "model", None) or getattr(entry, "name", None)
        if isinstance(name, str) and name.strip():
            names.append(name.strip())
    return names


def _extract_assistant_text(chat_response: Any) -> str:
    """Extract reply text safely from either a dict or typed ollama ChatResponse."""
    message_obj: Any = None
    if isinstance(chat_response, dict):
        message_obj = chat_response.get("message")
    elif hasattr(chat_response, "message"):
        message_obj = getattr(chat_response, "message")

    if isinstance(message_obj, dict):
        content = message_obj.get("content")
    elif message_obj is not None and hasattr(message_obj, "content"):
        content = getattr(message_obj, "content")
    else:
        return ""

    return content.strip() if isinstance(content, str) else ""


def _scrub_contact_info(text: str) -> str:
    """Remove accidental email addresses or phone numbers before sending to Ollama."""
    cleaned = _EMAIL_SCRUB.sub("[redacted-email]", text)
    cleaned = _PHONE_SCRUB.sub("[redacted-phone]", cleaned)
    return cleaned


def _classify_exception(exc: Exception, model: str, host: str) -> tuple[str, str]:
    """Map common network, timeout, and Ollama client errors to clear messages."""
    err_text = str(exc).lower()
    err_name = type(exc).__name__.lower()

    if isinstance(exc, TimeoutError) or "timeout" in err_name or "timed out" in err_text:
        return (
            "timeout",
            f"The local model ({model}) took too long to respond and timed out. "
            "Try asking a shorter question or retry once your computer has more free memory.",
        )

    if (
        isinstance(exc, ConnectionError)
        or "connect" in err_name
        or "connection refused" in err_text
        or "failed to connect" in err_text
        or "winerror 10061" in err_text
    ):
        return (
            "unavailable",
            f"Could not reach the local Ollama server at {host}. "
            "Start Ollama (or run `ollama serve` in a terminal) and try again.",
        )

    if "not found" in err_text and ("model" in err_text or model.lower() in err_text):
        return (
            "model_missing",
            f"The local model '{model}' was not found in Ollama. "
            "Check installed models with `ollama list`.",
        )

    status_code = getattr(exc, "status_code", None)
    if status_code == 404:
        return (
            "model_missing",
            f"The local model '{model}' was not found in Ollama. "
            "Check installed models with `ollama list`.",
        )

    return (
        "error",
        f"Local Ollama assistant encountered an error: {type(exc).__name__}. "
        "Please make sure Ollama is running locally and try again.",
    )


def check_ollama_status(
    host: str = DEFAULT_OLLAMA_HOST,
    model: str = DEFAULT_MODEL,
    timeout: float = 5.0,
    client: Any | None = None,
) -> OllamaStatus:
    """Check whether local Ollama is reachable and has the target model installed."""
    if not is_local_ollama_host(host):
        return OllamaStatus(
            available=False,
            model_ready=False,
            host=host,
            model=model,
            status="disallowed_host",
            message=(
                f"Blocked non-local Ollama host '{host}'. For privacy, NextStep AI allows "
                "only localhost or 127.0.0.1 connections."
            ),
        )

    active_client = client
    if active_client is None:
        ollama_mod = _import_ollama_module()
        if ollama_mod is None:
            return OllamaStatus(
                available=False,
                model_ready=False,
                host=host,
                model=model,
                status="package_missing",
                message=(
                    "The 'ollama' Python package is not installed in this environment. "
                    "Install it inside .venv using: pip install ollama"
                ),
            )
        active_client = ollama_mod.Client(host=host, timeout=timeout)

    try:
        response = active_client.list()
    except Exception as exc:
        err_status, err_msg = _classify_exception(exc, model=model, host=host)
        return OllamaStatus(
            available=False,
            model_ready=False,
            host=host,
            model=model,
            status=err_status,
            message=err_msg,
        )

    model_names = _extract_model_names(response)
    model_ready = model in model_names

    if not model_ready:
        return OllamaStatus(
            available=True,
            model_ready=False,
            host=host,
            model=model,
            status="model_missing",
            message=(
                f"Ollama is running locally, but '{model}' was not found in your installed models "
                f"({', '.join(model_names) if model_names else 'none'})."
            ),
            available_models=model_names,
        )

    return OllamaStatus(
        available=True,
        model_ready=True,
        host=host,
        model=model,
        status="ready",
        message=f"Connected locally to Ollama at {host} using model '{model}'.",
        available_models=model_names,
    )


def build_career_context(
    analysis: ResumeAnalysisResult,
    match_summary: JobMatchingSummary,
    rec_report: RecommendationReport,
    gap_report: SkillGapReport,
) -> str:
    """Build a concise, privacy-safe factual context from Phases 4–7 outputs.

    Deliberately excludes raw email addresses, phone numbers, and URLs so
    personal contact details are never placed inside the LLM prompt.
    """
    lines: list[str] = ["VERIFIED ANALYSIS CONTEXT (Phases 4–7):"]

    # Phase 4: Resume Analysis
    lines.append(
        f"- Resume Quality Score (NOT an official ATS score): "
        f"{analysis.total_score}/100 ({analysis.rating})"
    )
    lines.append(f"- Resume Word Count: {analysis.word_count}")
    lines.append(
        f"- Technical Skills Found ({len(analysis.skills.technical_skills)}): "
        + (", ".join(analysis.skills.technical_skills) if analysis.skills.technical_skills else "None detected")
    )
    lines.append(
        f"- Soft Skills Found ({len(analysis.skills.soft_skills)}): "
        + (", ".join(analysis.skills.soft_skills) if analysis.skills.soft_skills else "None detected")
    )
    lines.append(
        f"- Sections Detected: Education={'Yes' if analysis.education.found else 'No'}, "
        f"Projects={'Yes' if analysis.projects.found else 'No'}, "
        f"Experience/Internships={'Yes' if analysis.experience.found else 'No'}, "
        f"Summary/Objective={'Yes' if analysis.summary_found else 'No'}, "
        f"Certifications={'Yes' if analysis.certifications_found else 'No'}"
    )
    lines.append(
        f"- Contact Info Present (boolean only, values omitted): "
        f"Email={'Yes' if analysis.has_email else 'No'}, "
        f"Phone={'Yes' if analysis.has_phone else 'No'}, "
        f"Portfolio/Profile Links={'Yes' if analysis.has_links else 'No'}"
    )

    if analysis.strengths:
        lines.append("- Strengths: " + " | ".join(analysis.strengths[:5]))
    if analysis.missing_information:
        lines.append("- Missing Resume Info: " + " | ".join(analysis.missing_information[:5]))
    if analysis.suggestions:
        lines.append("- Existing Resume Suggestions: " + " | ".join(analysis.suggestions[:5]))

    # Phase 5 & 6: Top Recommendations
    lines.append(f"- Total Sample Jobs Evaluated: {match_summary.total_jobs_evaluated}")
    lines.append(f"- Recommended Career Direction: {rec_report.career_direction}")
    if rec_report.top_recommendations:
        lines.append("- Top Recommended Jobs (sample dataset only):")
        for idx, rec in enumerate(rec_report.top_recommendations, start=1):
            missing_preview = ", ".join(rec.missing_skills[:4]) if rec.missing_skills else "None"
            lines.append(
                f"  {idx}. {rec.title} ({rec.category}, {rec.experience_level}) — "
                f"{rec.match_percentage:.1f}% [{rec.group}] | Missing required: {missing_preview}"
            )
    else:
        lines.append("- Top Recommended Jobs: None met the minimum 10% relevance threshold.")

    # Phase 7: Skill Gap Priorities
    if gap_report.has_recommendations:
        high = [f"{g.skill} (req by {len(g.required_in_jobs)} jobs)" for g in gap_report.high_priority[:6]]
        med = [g.skill for g in gap_report.medium_priority[:8]]
        low = [g.skill for g in gap_report.low_priority[:8]]
        lines.append("- High Priority Missing Skills: " + (", ".join(high) if high else "None"))
        lines.append("- Medium Priority Missing Skills: " + (", ".join(med) if med else "None"))
        lines.append("- Low Priority (Preferred) Skills: " + (", ".join(low) if low else "None"))
    else:
        lines.append("- Skill Gap Status: No recommended jobs met threshold yet; focus on fundamentals.")

    return _scrub_contact_info("\n".join(lines))


def _trim_history(history: list[dict[str, str]] | None) -> list[dict[str, str]]:
    """Keep only valid recent user/assistant messages up to MAX_HISTORY_MESSAGES."""
    if not history:
        return []
    valid: list[dict[str, str]] = []
    for entry in history:
        if not isinstance(entry, dict):
            continue
        role = entry.get("role")
        content = entry.get("content")
        if role in {"user", "assistant"} and isinstance(content, str) and content.strip():
            valid.append({"role": role, "content": _scrub_contact_info(content.strip())})
    return valid[-MAX_HISTORY_MESSAGES:]


def ask_career_assistant(
    question: str,
    context: str,
    history: list[dict[str, str]] | None = None,
    model: str = DEFAULT_MODEL,
    host: str = DEFAULT_OLLAMA_HOST,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    client: Any | None = None,
) -> AssistantResponse:
    """Send a grounded career question to the local Ollama model and return a safe reply."""
    cleaned_question = (question or "").strip()
    if not cleaned_question:
        return AssistantResponse(
            success=False,
            status="empty_question",
            model=model,
            error_message="Please enter a career question before clicking Ask.",
        )

    if not is_local_ollama_host(host):
        return AssistantResponse(
            success=False,
            status="disallowed_host",
            model=model,
            error_message=(
                f"Blocked non-local Ollama host '{host}'. For privacy, NextStep AI allows "
                "only localhost or 127.0.0.1 connections."
            ),
        )

    active_client = client
    if active_client is None:
        ollama_mod = _import_ollama_module()
        if ollama_mod is None:
            return AssistantResponse(
                success=False,
                status="package_missing",
                model=model,
                error_message=(
                    "The 'ollama' Python package is not installed in .venv. "
                    "Install it with: pip install ollama"
                ),
            )
        active_client = ollama_mod.Client(host=host, timeout=timeout)

    safe_context = _scrub_contact_info((context or "").strip())
    safe_question = _scrub_contact_info(cleaned_question)

    messages: list[dict[str, str]] = [
        {"role": "system", "content": f"{SYSTEM_PROMPT}\n\n{safe_context}"},
    ]
    messages.extend(_trim_history(history))
    messages.append({"role": "user", "content": safe_question})

    try:
        response = active_client.chat(
            model=model,
            messages=messages,
            options={"temperature": 0.2},
        )
    except Exception as exc:
        err_status, err_msg = _classify_exception(exc, model=model, host=host)
        return AssistantResponse(
            success=False,
            status=err_status,
            model=model,
            error_message=err_msg,
        )

    answer_text = _extract_assistant_text(response)
    if not answer_text:
        return AssistantResponse(
            success=False,
            status="empty_response",
            model=model,
            error_message=(
                f"The local model ({model}) returned an empty or invalid response. "
                "Please rephrase your question and try again."
            ),
        )

    return AssistantResponse(
        success=True,
        status="ok",
        answer=answer_text,
        model=model,
    )
