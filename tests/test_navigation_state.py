# ==============================================================================
# Regression Tests for NextStep AI — Pending Navigation & Upload Flow
# (tests/test_navigation_state.py)
# ==============================================================================
# Reproduces and guards against StreamlitWidgetAlreadyInstantiatedError when
# uploading a first resume, replacing an existing resume, clearing a resume,
# or navigating across all 8 dashboard pages.
#
# Run with:
#     pytest -v tests/test_navigation_state.py
# ==============================================================================

from pathlib import Path

import pymupdf
from streamlit.testing.v1 import AppTest

import app as nextstep_app


APP_PATH = str(Path(__file__).resolve().parent.parent / "app.py")


def _make_sample_pdf(text: str) -> bytes:
    """Generate a valid in-memory PDF for upload regression testing."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


RESUME_A_TEXT = (
    "Career Objective\nSeeking a Python Developer role.\n"
    "Education\nB.Tech Computer Science, 2026\n"
    "Technical Skills\nPython, SQL, FastAPI, REST APIs, Git, PostgreSQL\n"
    "Soft Skills\nCommunication, Teamwork, Problem Solving\n"
    "Projects\nBuilt a FastAPI notes API backed by PostgreSQL.\n"
)

RESUME_B_TEXT = (
    "Career Objective\nSeeking a Frontend Developer role.\n"
    "Education\nBCA, 2026\n"
    "Technical Skills\nHTML, CSS, JavaScript, React, TypeScript, Tailwind CSS, Git\n"
    "Soft Skills\nAttention to Detail, Collaboration\n"
    "Projects\nBuilt a responsive React task tracker with TypeScript.\n"
)


def _run_lifecycle_script(tmp_path: Path, filename: str, pdf_bytes: bytes, initial_page: str) -> AppTest:
    """Run real Streamlit widget lifecycle: apply_pending -> render_sidebar -> _process_and_store_resume -> rerun."""
    driver = tmp_path / "nav_driver.py"
    driver.write_text(
        f"""
import sys
sys.path.insert(0, r"{Path(__file__).resolve().parent.parent}")
import streamlit as st
import app

app.apply_pending_navigation()
selected = app.render_sidebar(has_active_resume=st.session_state.get("active_resume_data") is not None)

# Simulate user action AFTER sidebar radio widget (key='nav_page') is already instantiated
if st.session_state.pop("_do_upload", None) is not None:
    payload = st.session_state.pop("_upload_payload")
    app._process_and_store_resume(payload["bytes"], payload["name"])
    st.rerun()

if st.session_state.pop("_do_clear", False):
    app._clear_active_resume()
    st.rerun()

st.write(f"PAGE={{selected}}")
""",
        encoding="utf-8",
    )
    at = AppTest.from_file(str(driver), default_timeout=20)
    at.session_state["nav_page"] = initial_page
    at.run()
    assert not at.exception
    at.session_state["_do_upload"] = True
    at.session_state["_upload_payload"] = {"name": filename, "bytes": pdf_bytes}
    at.run()
    return at


def test_first_time_resume_upload_redirects_safely_without_widget_error(tmp_path: Path):
    pdf_a = _make_sample_pdf(RESUME_A_TEXT)
    at = _run_lifecycle_script(
        tmp_path, "first_resume.pdf", pdf_a, initial_page=nextstep_app.NAV_PAGES[1]
    )

    assert not at.exception, f"Unexpected exception: {[e.value for e in at.exception]}"
    # Pending key must be consumed and removed after transfer
    assert "pending_nav_page" not in at.session_state
    assert at.session_state["nav_page"] == nextstep_app.NAV_PAGES[0]
    assert at.session_state["active_resume_data"]["parse_result"].filename == "first_resume.pdf"
    assert at.session_state["active_resume_data"]["analysis"] is not None
    assert "Python" in at.session_state["active_resume_data"]["analysis"].skills.technical_skills


def test_replacing_existing_resume_resets_tracker_and_chat_and_redirects(tmp_path: Path):
    pdf_a = _make_sample_pdf(RESUME_A_TEXT)
    pdf_b = _make_sample_pdf(RESUME_B_TEXT)

    # First upload
    at = _run_lifecycle_script(
        tmp_path, "resume_a.pdf", pdf_a, initial_page=nextstep_app.NAV_PAGES[0]
    )
    assert not at.exception
    assert at.session_state["active_resume_data"]["parse_result"].filename == "resume_a.pdf"

    # Simulate user learning a skill, chatting, and navigating to Upload & Text
    at.session_state["learned_skills"] = {"Docker"}
    at.session_state["ai_chat_history"] = [
        {"role": "user", "content": "Old question"},
        {"role": "assistant", "content": "Old answer"},
    ]
    at.session_state["nav_page"] = nextstep_app.NAV_PAGES[1]
    at.run()
    assert not at.exception

    # Replace with a genuinely different resume AFTER sidebar radio widget is instantiated
    at.session_state["_do_upload"] = True
    at.session_state["_upload_payload"] = {"name": "resume_b.pdf", "bytes": pdf_b}
    at.run()

    assert not at.exception, f"Unexpected exception: {[e.value for e in at.exception]}"
    assert "pending_nav_page" not in at.session_state
    assert at.session_state["nav_page"] == nextstep_app.NAV_PAGES[0]
    # New resume analysis stored cleanly
    new_bundle = at.session_state["active_resume_data"]
    assert new_bundle["parse_result"].filename == "resume_b.pdf"
    assert "React" in new_bundle["analysis"].skills.technical_skills
    # Old candidate's progress and chat history must be reset for the new resume
    assert at.session_state["learned_skills"] == set()
    assert at.session_state["ai_chat_history"] == []


def test_clear_active_resume_button_redirects_safely_without_widget_error(tmp_path: Path):
    pdf_a = _make_sample_pdf(RESUME_A_TEXT)
    at = _run_lifecycle_script(
        tmp_path, "resume_a.pdf", pdf_a, initial_page=nextstep_app.NAV_PAGES[2]
    )
    assert not at.exception

    at.session_state["learned_skills"] = {"Docker"}
    at.session_state["ai_chat_history"] = [{"role": "user", "content": "Hi"}]
    at.session_state["nav_page"] = nextstep_app.NAV_PAGES[2]
    at.run()
    assert not at.exception

    # Trigger clear after radio widget instantiation
    at.session_state["_do_clear"] = True
    at.run()

    assert not at.exception, f"Unexpected exception: {[e.value for e in at.exception]}"
    assert "pending_nav_page" not in at.session_state
    assert at.session_state["nav_page"] == nextstep_app.NAV_PAGES[0]
    assert at.session_state["active_resume_data"] is None
    assert at.session_state["learned_skills"] == set()
    assert at.session_state["ai_chat_history"] == []


def test_same_file_rerun_preserves_state_and_all_8_pages_render():
    pdf_a = _make_sample_pdf(RESUME_A_TEXT)
    at = AppTest.from_file(APP_PATH, default_timeout=25)
    at.run()
    assert not at.exception  # Welcome & Upload screen renders cleanly

    # Seed analyzed resume + progress + chat history
    from modules.job_matcher import match_analysis_to_jobs
    from modules.recommendation import generate_recommendations
    from modules.resume_analyzer import analyze_resume
    from modules.resume_parser import parse_resume
    from modules.skill_gap import analyze_skill_gaps

    pr = parse_resume(pdf_a, "demo.pdf")
    an = analyze_resume(pr.text)
    ms = match_analysis_to_jobs(pr.text, an)
    rr = generate_recommendations(an, ms)
    gr = analyze_skill_gaps(an, ms, rr)
    import hashlib
    sig = hashlib.sha256(pdf_a + b"demo.pdf").hexdigest()

    at.session_state["active_resume_data"] = {
        "signature": sig,
        "parse_result": pr,
        "analysis": an,
        "match_summary": ms,
        "rec_report": rr,
        "gap_report": gr,
    }
    at.session_state["learned_skills"] = {"Docker"}
    at.session_state["ai_chat_history"] = [
        {"role": "user", "content": "What should I learn first?"},
        {"role": "assistant", "content": "Focus on Docker."},
    ]

    for page in nextstep_app.NAV_PAGES:
        at.session_state["nav_page"] = page
        at.run()
        assert not at.exception, f"Page '{page}' raised: {[e.value for e in at.exception]}"
        assert "Docker" in at.session_state["learned_skills"]
        assert len(at.session_state["ai_chat_history"]) == 2
        assert at.session_state["active_resume_data"]["parse_result"].filename == "demo.pdf"


def test_apply_pending_navigation_ignores_invalid_target(tmp_path: Path):
    driver = tmp_path / "invalid_pending_driver.py"
    driver.write_text(
        f"""
import sys
sys.path.insert(0, r"{Path(__file__).resolve().parent.parent}")
import streamlit as st
import app

app.apply_pending_navigation()
st.write("OK")
""",
        encoding="utf-8",
    )
    at = AppTest.from_file(str(driver), default_timeout=15)
    at.session_state["nav_page"] = nextstep_app.NAV_PAGES[3]
    at.session_state["pending_nav_page"] = "NON_EXISTENT_PAGE"
    at.run()

    assert not at.exception
    assert "pending_nav_page" not in at.session_state
    assert at.session_state["nav_page"] == nextstep_app.NAV_PAGES[3]
