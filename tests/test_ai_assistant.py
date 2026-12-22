# ==============================================================================
# Offline Tests for NextStep AI — Phase 8 Local AI Career Assistant
# (tests/test_ai_assistant.py)
# ==============================================================================
# All tests use lightweight mock clients so NO Ollama server or AI model needs
# to run or download during testing.
#
# Run all tests from the project root with:
#     pytest -v
# ==============================================================================

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from modules import ai_assistant
from modules.ai_assistant import (
    DEFAULT_MODEL,
    MAX_HISTORY_MESSAGES,
    SUGGESTED_QUESTIONS,
    ask_career_assistant,
    build_career_context,
    check_ollama_status,
    is_local_ollama_host,
)
from modules.job_matcher import match_analysis_to_jobs
from modules.recommendation import generate_recommendations
from modules.resume_analyzer import analyze_resume
from modules.skill_gap import analyze_skill_gaps


DATA_DIR = Path(__file__).resolve().parent.parent / "data"
TEST_CASES = json.loads((DATA_DIR / "test_cases.json").read_text(encoding="utf-8"))


class FakeOllamaClient:
    """Minimal mock mimicking ollama.Client for offline testing."""

    def __init__(self, models=None, chat_response=None, error=None):
        self.models = models if models is not None else [{"model": DEFAULT_MODEL}]
        self.chat_response = chat_response
        self.error = error
        self.last_chat_kwargs = None

    def list(self):
        if self.error:
            raise self.error
        return {"models": self.models}

    def chat(self, **kwargs):
        self.last_chat_kwargs = kwargs
        if self.error:
            raise self.error
        return self.chat_response


def _build_pipeline_outputs(resume_text: str):
    analysis = analyze_resume(resume_text)
    matches = match_analysis_to_jobs(resume_text, analysis)
    recs = generate_recommendations(analysis, matches)
    gaps = analyze_skill_gaps(analysis, matches, recs)
    return analysis, matches, recs, gaps


# --- Local-Only Host Enforcement Tests ---

@pytest.mark.parametrize(
    "host",
    [
        "http://localhost:11434",
        "http://127.0.0.1:11434",
        "http://localhost",
        "http://127.0.0.1",
    ],
)
def test_local_hosts_allowed(host: str):
    assert is_local_ollama_host(host) is True


@pytest.mark.parametrize(
    "host",
    [
        "https://api.openai.com",
        "http://example.com:11434",
        "http://192.168.1.50:11434",
        "http://localhost.evil.com:11434",
        "http://user:pass@localhost:11434",
        "ftp://localhost:11434",
        "",
    ],
)
def test_non_local_hosts_blocked(host: str):
    assert is_local_ollama_host(host) is False
    status = check_ollama_status(host=host, client=FakeOllamaClient())
    assert status.available is False
    assert status.status == "disallowed_host"

    reply = ask_career_assistant("Hi", "context", host=host, client=FakeOllamaClient())
    assert reply.success is False
    assert reply.status == "disallowed_host"


# --- Status Check Tests ---

def test_status_ready_when_model_present():
    client = FakeOllamaClient(models=[{"model": "llama3:latest"}])
    status = check_ollama_status(client=client)
    assert status.available is True
    assert status.model_ready is True
    assert status.status == "ready"
    assert "llama3:latest" in status.available_models


def test_status_supports_typed_model_objects():
    typed_response = SimpleNamespace(models=[SimpleNamespace(model="llama3:latest")])
    class TypedClient:
        def list(self):
            return typed_response
    status = check_ollama_status(client=TypedClient())
    assert status.status == "ready"
    assert status.model_ready is True


def test_status_model_missing():
    client = FakeOllamaClient(models=[{"model": "mistral:latest"}])
    status = check_ollama_status(client=client)
    assert status.available is True
    assert status.model_ready is False
    assert status.status == "model_missing"


def test_status_unavailable_on_connection_error():
    client = FakeOllamaClient(error=ConnectionError("Connection refused"))
    status = check_ollama_status(client=client)
    assert status.available is False
    assert status.status == "unavailable"


def test_status_package_missing(monkeypatch):
    monkeypatch.setattr(ai_assistant, "_import_ollama_module", lambda: None)
    status = check_ollama_status()
    assert status.available is False
    assert status.status == "package_missing"


# --- Privacy & Grounding Context Tests ---

def test_build_career_context_grounded_and_redacts_contact_info():
    sample = TEST_CASES[0]  # CAND-001 Python backend student
    resume_text = "\n".join([
        "Contact: private.student@example.com | +91 98765 43210 | https://github.com/private",
        "Education",
        sample["education"],
        "Technical Skills",
        ", ".join(sample["technical_skills"]),
        "Soft Skills",
        ", ".join(sample["soft_skills"]),
        "Projects",
        "Built a FastAPI student notes API with PostgreSQL.",
    ])
    analysis, matches, recs, gaps = _build_pipeline_outputs(resume_text)
    context = build_career_context(analysis, matches, recs, gaps)

    # Real grounded facts must be present
    assert "Python" in context
    assert "NOT an official ATS score" in context
    assert "Experience/Internships=No" in context  # Never invents experience
    assert rec_title_present(recs, context)

    # Raw private contact details must NOT leak into context
    assert "private.student@example.com" not in context
    assert "98765 43210" not in context
    assert "github.com/private" not in context


def rec_title_present(recs, context: str) -> bool:
    return bool(recs.top_recommendations) and recs.top_recommendations[0].title in context


def test_build_career_context_handles_minimal_beginner():
    beginner = next(c for c in TEST_CASES if c["case_id"] == "CAND-012")
    resume_text = f"Education\n{beginner['education']}\nTechnical Skills\nHTML, CSS"
    analysis, matches, recs, gaps = _build_pipeline_outputs(resume_text)
    context = build_career_context(analysis, matches, recs, gaps)

    assert "HTML" in context
    assert "CSS" in context
    assert "Experience/Internships=No" in context


# --- Ask Career Assistant Tests ---

def test_ask_career_assistant_success_and_history_cap():
    fake_client = FakeOllamaClient(
        chat_response={"message": {"content": "Focus on Docker and Authentication & JWT next."}}
    )
    long_history = [
        {"role": "user" if i % 2 == 0 else "assistant", "content": f"Message {i}"}
        for i in range(12)
    ]

    reply = ask_career_assistant(
        question="What should I learn first?",
        context="Skills: Python, SQL. Email leak test: student@example.com",
        history=long_history,
        client=fake_client,
    )

    assert reply.success is True
    assert reply.status == "ok"
    assert "Docker" in reply.answer
    assert reply.model == DEFAULT_MODEL

    sent_messages = fake_client.last_chat_kwargs["messages"]
    # 1 system + MAX_HISTORY_MESSAGES + 1 current user prompt
    assert len(sent_messages) == 1 + MAX_HISTORY_MESSAGES + 1
    assert sent_messages[0]["role"] == "system"
    assert "Never invent" in sent_messages[0]["content"]
    assert "student@example.com" not in sent_messages[0]["content"]
    assert sent_messages[-1] == {"role": "user", "content": "What should I learn first?"}


def test_ask_empty_question_rejected():
    reply = ask_career_assistant("   \n ", "context", client=FakeOllamaClient())
    assert reply.success is False
    assert reply.status == "empty_question"


def test_ask_handles_connection_error():
    client = FakeOllamaClient(error=ConnectionError("WinError 10061 connection refused"))
    reply = ask_career_assistant("Help me", "context", client=client)
    assert reply.success is False
    assert reply.status == "unavailable"
    assert "ollama serve" in reply.error_message.lower()


def test_ask_handles_timeout_error():
    client = FakeOllamaClient(error=TimeoutError("Request timed out"))
    reply = ask_career_assistant("Help me", "context", client=client)
    assert reply.success is False
    assert reply.status == "timeout"
    assert "timed out" in reply.error_message.lower()


def test_ask_handles_model_missing_error():
    class FakeNotFoundError(Exception):
        status_code = 404

    client = FakeOllamaClient(error=FakeNotFoundError("model 'llama3:latest' not found"))
    reply = ask_career_assistant("Help me", "context", client=client)
    assert reply.success is False
    assert reply.status == "model_missing"


def test_ask_handles_empty_or_malformed_response():
    for bad_payload in ({}, {"message": {}}, {"message": {"content": "   "}}, None):
        client = FakeOllamaClient(chat_response=bad_payload)
        reply = ask_career_assistant("Help me", "context", client=client)
        assert reply.success is False
        assert reply.status == "empty_response"


def test_ask_handles_unexpected_exception():
    client = FakeOllamaClient(error=RuntimeError("unexpected crash"))
    reply = ask_career_assistant("Help me", "context", client=client)
    assert reply.success is False
    assert reply.status == "error"


def test_suggested_questions_non_empty():
    assert len(SUGGESTED_QUESTIONS) >= 3
    assert all(isinstance(q, str) and q.strip() for q in SUGGESTED_QUESTIONS)


@pytest.mark.parametrize(
    ("raw_text", "leaked_email"),
    [
        ("Contact: student@example.com for details", "student@example.com"),
        ("File: student@example.com_resume.pdf", "student@example.com"),
        ("Email: first.last+tag@college.edu, phone omitted", "first.last+tag@college.edu"),
        ("Reach me at (user.name@domain.org).", "user.name@domain.org"),
        ("Backup: alt_mail@sub.example.co.in; ready", "alt_mail@sub.example.co.in"),
        ("Saved as demo@example.com!", "demo@example.com"),
    ],
)
def test_email_scrub_redacts_normal_and_punctuated_emails(raw_text: str, leaked_email: str):
    scrubbed = ai_assistant._scrub_contact_info(raw_text)
    assert leaked_email not in scrubbed
    assert "[redacted-email]" in scrubbed


def test_email_scrub_preserves_normal_text():
    sample = "Skills: Python, FastAPI, REST APIs, PostgreSQL, Docker."
    assert ai_assistant._scrub_contact_info(sample) == sample
