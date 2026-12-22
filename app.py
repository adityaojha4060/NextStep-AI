# ==============================================================================
# NextStep AI — Professional Career-Tech Dashboard (app.py)
# ==============================================================================
# Integrated Milestones (Phases 1–9):
#   - Phase 2: Resume Upload & Text Extraction (PDF / DOCX, in memory)
#   - Phase 4: Transparent Resume Analysis Engine
#   - Phase 5: Job Matching Engine (Local TF-IDF + Canonical Skill Match)
#   - Phase 6: Personalized Job Recommendation System
#   - Phase 7: Skill Gap Analysis, Learning Roadmap & Local Progress Tracker
#   - Phase 8: Local AI Career Assistant (Ollama / llama3:latest, localhost only)
#   - Phase 9: Multi-Page Blue & White Dashboard, Plotly Charts & PDF Report
#
# Run locally with:
#     streamlit run app.py
# ==============================================================================

from __future__ import annotations

import hashlib
import html
import json
from pathlib import Path

import streamlit as st

from modules.ai_assistant import (
    DEFAULT_MODEL,
    DEFAULT_OLLAMA_HOST,
    MAX_HISTORY_MESSAGES,
    SUGGESTED_QUESTIONS,
    ask_career_assistant,
    build_career_context,
    check_ollama_status,
)
from modules.job_matcher import MATCH_WEIGHTS, JobMatchingSummary, match_analysis_to_jobs
from modules.recommendation import (
    BEST_MATCH_THRESHOLD,
    BEGINNER_MIN_THRESHOLD,
    EXPLORE_MIN_THRESHOLD,
    JobRecommendation,
    RecommendationReport,
    generate_recommendations,
)
from modules.resume_analyzer import ResumeAnalysisResult, analyze_resume
from modules.resume_parser import MAX_FILE_SIZE_MB, ResumeParseResult, parse_resume
from modules.skill_extractor import format_category_label
from modules.skill_gap import SkillGapReport, analyze_skill_gaps
from utils.charts import (
    create_job_match_chart,
    create_score_breakdown_chart,
    create_score_gauge,
    create_skill_gap_chart,
    create_skills_balance_chart,
    create_skills_by_category_chart,
)
from utils.pdf_report import generate_pdf_report


STYLES_PATH = Path(__file__).resolve().parent / "assets" / "styles.css"

NAV_PAGES = [
    "🏠 Overview Dashboard",
    "📄 Upload & Text",
    "🧠 Resume Analysis",
    "🎯 Job Matching",
    "🚀 Recommendations",
    "🗺️ Skill Gap & Roadmap",
    "💬 AI Career Assistant",
    "📥 PDF Report",
]


def load_custom_styles() -> None:
    """Load NextStep AI's external blue-and-white stylesheet safely."""
    if STYLES_PATH.exists():
        css = STYLES_PATH.read_text(encoding="utf-8")
        st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def render_metric_card(label: str, value: str, subtext: str = "") -> None:
    """Render a clean elevated metric card with safe HTML escaping."""
    safe_label = html.escape(str(label))
    safe_value = html.escape(str(value))
    sub_html = (
        f'<div class="info-card-sub">{html.escape(str(subtext))}</div>'
        if subtext
        else ""
    )
    st.markdown(
        f"""
        <div class="info-card">
            <div class="info-card-label">{safe_label}</div>
            <div class="info-card-value">{safe_value}</div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_skill_chips(skills: list[str], css_class: str = "skill-chip") -> None:
    """Render wrapped rounded skill badges with safe HTML escaping."""
    chips_html = "".join(
        f'<span class="{css_class}">{html.escape(skill)}</span>' for skill in skills
    )
    st.markdown(chips_html, unsafe_allow_html=True)


def render_banner(badge: str, subtitle: str) -> None:
    """Render the consistent NextStep AI navy-to-royal-blue header banner."""
    st.markdown(
        f"""
        <div class="brand-banner">
            <div class="phase-badge">{html.escape(badge)}</div>
            <h1>NextStep AI</h1>
            <p>{html.escape(subtitle)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def apply_pending_navigation() -> None:
    """Transfer any queued destination into 'nav_page' before creating widgets.

    Streamlit forbids modifying a widget's session_state key after that widget
    has been instantiated in the same script run. Call this at the top of main()
    before render_sidebar() creates the radio widget.
    """
    pending = st.session_state.pop("pending_nav_page", None)
    if pending in NAV_PAGES:
        st.session_state["nav_page"] = pending
    elif "nav_page" not in st.session_state or st.session_state["nav_page"] not in NAV_PAGES:
        st.session_state["nav_page"] = NAV_PAGES[0]


def _process_and_store_resume(file_bytes: bytes, filename: str) -> None:
    """Parse and run Phases 4–7 strictly in memory, caching results in session state."""
    signature = hashlib.sha256(file_bytes + filename.encode("utf-8", errors="ignore")).hexdigest()
    existing = st.session_state.get("active_resume_data")
    if existing and existing.get("signature") == signature:
        return

    parse_result = parse_resume(file_bytes, filename)
    bundle: dict = {
        "signature": signature,
        "parse_result": parse_result,
        "analysis": None,
        "match_summary": None,
        "rec_report": None,
        "gap_report": None,
    }

    if parse_result.success:
        analysis = analyze_resume(parse_result.text)
        match_summary = match_analysis_to_jobs(parse_result.text, analysis)
        rec_report = generate_recommendations(analysis, match_summary)
        gap_report = analyze_skill_gaps(analysis, match_summary, rec_report)
        bundle.update(
            {
                "analysis": analysis,
                "match_summary": match_summary,
                "rec_report": rec_report,
                "gap_report": gap_report,
            }
        )
        # Queue navigation safely — applied BEFORE st.radio(key="nav_page") on the next rerun
        st.session_state["pending_nav_page"] = NAV_PAGES[0]

    # Reset per-resume tracker/chat state only when a genuinely NEW resume is uploaded
    st.session_state["active_resume_data"] = bundle
    st.session_state["learned_skills"] = set()
    st.session_state["ai_chat_history"] = []
    st.session_state["ai_draft_question"] = ""


def _clear_active_resume() -> None:
    """Clear the active resume and queue safe navigation back to the landing page."""
    st.session_state["active_resume_data"] = None
    st.session_state["learned_skills"] = set()
    st.session_state["ai_chat_history"] = []
    st.session_state["ai_draft_question"] = ""
    st.session_state["pending_nav_page"] = NAV_PAGES[0]


def render_sidebar(has_active_resume: bool) -> str:
    """Render sidebar navigation, active resume summary, and privacy notice."""
    with st.sidebar:
        st.markdown("## NextStep AI")
        st.caption("Your Skills. Your Future. Your Next Step.")
        st.divider()

        selected_page = st.radio(
            "Dashboard Navigation",
            options=NAV_PAGES,
            key="nav_page",
            label_visibility="visible",
        )

        if has_active_resume:
            bundle = st.session_state["active_resume_data"]
            parse_result: ResumeParseResult = bundle["parse_result"]
            st.markdown(
                f"""
                <div class="sidebar-box">
                    <strong>Active Resume</strong><br>
                    {html.escape(parse_result.filename)}<br>
                    <span style="color:#BFDBFE;">{html.escape(parse_result.file_type or 'File')} • {html.escape(parse_result.file_size_display)}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if st.button("Upload New / Clear Resume", width="stretch"):
                _clear_active_resume()
                st.rerun()

        st.markdown(
            """
            <div class="sidebar-box">
                <strong>Privacy &amp; Local AI</strong><br>
                Resumes are processed strictly in memory on your computer.
                No cloud uploads, no database, and Ollama connects only to
                <code>localhost</code> / <code>127.0.0.1</code>.
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown(
            f"""
            <div class="sidebar-box">
                <strong>Supported Formats</strong><br>
                • Text-based PDF (<code>.pdf</code>)<br>
                • Microsoft Word (<code>.docx</code>)<br>
                • Max size: {MAX_FILE_SIZE_MB} MB
            </div>
            """,
            unsafe_allow_html=True,
        )

    return selected_page


# ==============================================================================
# Individual Dashboard Pages (Preserving All Sections 1–8)
# ==============================================================================

def render_welcome_upload_page() -> None:
    """Landing screen before a resume is uploaded."""
    render_banner(
        "AI RESUME ANALYZER & CAREER PLATFORM",
        "Your Skills. Your Future. Your Next Step. — Upload a PDF or DOCX resume to launch your personalized local career dashboard.",
    )

    st.subheader("1. Upload Your Resume")
    uploaded_file = st.file_uploader(
        "Choose a PDF or DOCX resume file",
        type=["pdf", "docx"],
        help=(
            f"Only .pdf and .docx files up to {MAX_FILE_SIZE_MB} MB are accepted. "
            "Files are processed in memory and never saved or uploaded externally."
        ),
        key="main_resume_uploader",
    )

    if uploaded_file is not None:
        _process_and_store_resume(uploaded_file.getvalue(), uploaded_file.name)
        st.rerun()

    st.markdown("#### What NextStep AI Analyzes Locally")
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.markdown(
            '<div class="welcome-card"><h4>🧠 Resume Analysis</h4>'
            "<p>Detects technical &amp; soft skills, core sections, and calculates a transparent quality score (not an official ATS score).</p></div>",
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            '<div class="welcome-card"><h4>🎯 Job Matching</h4>'
            "<p>Compares your resume against 26 sample entry-level roles using canonical skills and TF-IDF relevance.</p></div>",
            unsafe_allow_html=True,
        )
    with c3:
        st.markdown(
            '<div class="welcome-card"><h4>🗺️ Skill Gap Roadmap</h4>'
            "<p>Prioritizes missing skills into an ordered student learning roadmap with a local session progress tracker.</p></div>",
            unsafe_allow_html=True,
        )
    with c4:
        st.markdown(
            '<div class="welcome-card"><h4>💬 Local AI &amp; PDF Report</h4>'
            "<p>Ask career questions via local Ollama (<code>llama3:latest</code>) and export a privacy-safe PDF summary.</p></div>",
            unsafe_allow_html=True,
        )


def render_overview_dashboard(
    parse_result: ResumeParseResult,
    analysis: ResumeAnalysisResult,
    match_summary: JobMatchingSummary,
    rec_report: RecommendationReport,
    gap_report: SkillGapReport,
) -> None:
    """Main landing page after a resume is analyzed: KPIs + Plotly charts + PDF download."""
    render_banner(
        "OVERVIEW DASHBOARD",
        "Your Skills. Your Future. Your Next Step. — Interactive summary grounded strictly in your uploaded resume.",
    )

    # Top KPI Strip
    top_job = rec_report.top_recommendations[0] if rec_report.top_recommendations else None
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_metric_card("Quality Score", f"{analysis.total_score} / 100", f"{analysis.rating} • Not an official ATS score")
    with k2:
        render_metric_card(
            "Skills Detected",
            f"{len(analysis.skills.technical_skills)} Tech / {len(analysis.skills.soft_skills)} Soft",
            f"{len(analysis.skills.skills_by_category)} technical category group(s)",
        )
    with k3:
        if top_job:
            render_metric_card("Top Recommended Role", f"{top_job.match_percentage:.1f}%", top_job.title)
        else:
            render_metric_card("Top Recommended Role", "No Match ≥ 10%", "Add core skills to match")
    with k4:
        render_metric_card(
            "High-Priority Gaps",
            str(len(gap_report.high_priority)),
            f"{len(gap_report.gap_items)} total gap skill(s) across top roles",
        )

    # Career Direction + Quick PDF Export Strip
    dir_col, pdf_col = st.columns([3, 1.2])
    with dir_col:
        st.markdown(
            f"""
            <div class="score-hero">
                <div class="info-card-label">Recommended Career Direction</div>
                <div class="score-number" style="font-size:1.5rem;">{html.escape(rec_report.career_direction)}</div>
                <div class="score-sub">{html.escape(rec_report.career_direction_reason)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with pdf_col:
        learned = st.session_state.get("learned_skills", set())
        pdf_bytes = generate_pdf_report(
            parse_result=parse_result,
            analysis=analysis,
            match_summary=match_summary,
            rec_report=rec_report,
            gap_report=gap_report,
            learned_skills=learned,
        )
        st.markdown("<div style='height:0.6rem;'></div>", unsafe_allow_html=True)
        st.download_button(
            label="📥 Download PDF Report",
            data=pdf_bytes,
            file_name="NextStep_AI_Career_Report.pdf",
            mime="application/pdf",
            type="primary",
            width="stretch",
        )
        st.caption("Generated in memory. Contact details excluded.")

    # Interactive Charts Row 1: Score Gauge + Skills Balance
    r1_left, r1_right = st.columns(2)
    with r1_left:
        st.plotly_chart(create_score_gauge(analysis), width="stretch")
    with r1_right:
        st.plotly_chart(create_skills_balance_chart(analysis), width="stretch")

    # Interactive Charts Row 2: Job Match Comparison + Skill Gap Overview
    r2_left, r2_right = st.columns([1.25, 1])
    with r2_left:
        st.plotly_chart(create_job_match_chart(match_summary, top_n=10), width="stretch")
    with r2_right:
        st.plotly_chart(create_skill_gap_chart(gap_report), width="stretch")

    st.caption(
        "Disclaimer: Quality scores are transparent local estimates (not official ATS scores). "
        "Job matches and recommendations use a sample entry-level dataset and do not guarantee employment."
    )


def render_upload_and_text_section(parse_result: ResumeParseResult) -> None:
    """Display Sections 1–3: file metadata, extracted text, and option to replace file."""
    render_banner(
        "SECTIONS 1–3 • UPLOAD & TEXT EXTRACTION",
        "Inspect uploaded file details, readable resume text, or replace your active resume locally.",
    )

    st.subheader("1. Upload or Replace Resume")
    new_file = st.file_uploader(
        "Upload a different PDF or DOCX resume",
        type=["pdf", "docx"],
        help=f"Max size {MAX_FILE_SIZE_MB} MB. Processed strictly in memory.",
        key="replace_resume_uploader",
    )
    if new_file is not None:
        new_bytes = new_file.getvalue()
        new_sig = hashlib.sha256(new_bytes + new_file.name.encode("utf-8", errors="ignore")).hexdigest()
        if new_sig != st.session_state["active_resume_data"]["signature"]:
            _process_and_store_resume(new_bytes, new_file.name)
            st.rerun()

    st.subheader("2. Uploaded File Information")
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        render_metric_card("File Name", parse_result.filename)
    with col2:
        render_metric_card("File Type", parse_result.file_type or "Unknown")
    with col3:
        render_metric_card("File Size", parse_result.file_size_display)
    with col4:
        if parse_result.file_type == "PDF":
            render_metric_card("Pages", str(parse_result.page_count))
        elif parse_result.file_type == "DOCX":
            render_metric_card("Paragraphs / Tables", f"{parse_result.paragraph_count} / {parse_result.table_count}")
        else:
            render_metric_card("Status", "Unsupported")

    if not parse_result.success:
        if parse_result.status == "scanned_pdf":
            st.warning(f"**Scanned PDF Detected:** {parse_result.message}")
        elif parse_result.status in {"empty_document", "empty_file"}:
            st.warning(f"**Empty Document:** {parse_result.message}")
        else:
            st.error(f"**Unable to Process File:** {parse_result.message}")
        return

    s1, s2, s3 = st.columns(3)
    with s1:
        render_metric_card("Word Count", f"{parse_result.word_count:,}")
    with s2:
        render_metric_card("Character Count", f"{parse_result.char_count:,}")
    with s3:
        render_metric_card("Extraction Status", "Completed Locally")

    st.success(parse_result.message)

    st.subheader("3. Extracted Resume Text")
    preview_tab, raw_tab = st.tabs(["Readable Preview", "Copy-Friendly Text"])
    with preview_tab:
        safe_text = html.escape(parse_result.text)
        st.markdown(f'<div class="extracted-preview">{safe_text}</div>', unsafe_allow_html=True)
    with raw_tab:
        st.text_area(
            label="Extracted text (read-only)",
            value=parse_result.text,
            height=380,
            disabled=False,
            help="Click inside this box and press Ctrl+A, Ctrl+C to copy the extracted text.",
        )


def render_analysis_section(analysis: ResumeAnalysisResult) -> None:
    """Display Section 4: Resume Analysis + interactive Plotly breakdown charts."""
    st.subheader("4. NextStep AI Resume Analysis")

    st.markdown(
        f"""
        <div class="score-hero">
            <div class="info-card-label">{html.escape(analysis.score_label)}</div>
            <div class="score-number">{analysis.total_score} / 100 &nbsp;·&nbsp; {html.escape(analysis.rating)}</div>
            <div class="score-sub">
                Transparent, rule-based quality estimate built for students and freshers.
                It is <strong>not</strong> an official ATS score and never invents skills or experience.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.progress(analysis.total_score / 100)

    c_chart1, c_chart2 = st.columns(2)
    with c_chart1:
        st.plotly_chart(create_score_breakdown_chart(analysis), width="stretch")
    with c_chart2:
        st.plotly_chart(create_skills_by_category_chart(analysis), width="stretch")

    m1, m2, m3, m4 = st.columns(4)
    with m1:
        render_metric_card("Technical Skills", str(len(analysis.skills.technical_skills)))
    with m2:
        render_metric_card("Soft Skills", str(len(analysis.skills.soft_skills)))
    with m3:
        sections_found = sum([analysis.education.found, analysis.projects.found, analysis.experience.found])
        render_metric_card("Core Sections", f"{sections_found} / 3")
    with m4:
        checks_passed = sum(1 for passed in analysis.completeness_checklist.values() if passed)
        render_metric_card("Checklist Items", f"{checks_passed} / {len(analysis.completeness_checklist)}")

    tab_score, tab_skills, tab_sections, tab_feedback = st.tabs(
        ["Score Breakdown", "Detected Skills", "Sections Detected", "Feedback & Suggestions"]
    )

    with tab_score:
        st.markdown("#### How Your Score Was Calculated")
        rows = [
            {
                "Criterion": item.label,
                "Score": f"{item.score} / {item.max_score}",
                "Explanation": item.explanation,
            }
            for item in analysis.score_breakdown.values()
        ]
        st.dataframe(rows, width="stretch", hide_index=True)

        st.markdown("#### Resume Completeness Checklist")
        chk_col1, chk_col2 = st.columns(2)
        items = list(analysis.completeness_checklist.items())
        midpoint = (len(items) + 1) // 2
        for col, subset in ((chk_col1, items[:midpoint]), (chk_col2, items[midpoint:])):
            with col:
                for label, passed in subset:
                    st.write(f"{'✅' if passed else '⚪'} {label}")

    with tab_skills:
        st.markdown("#### Technical Skills Found")
        if analysis.skills.technical_skills:
            for category_key, cat_skills in analysis.skills.skills_by_category.items():
                st.markdown(f"**{format_category_label(category_key)}**")
                render_skill_chips(cat_skills, "skill-chip")
        else:
            st.info("No technical skills from data/skills.json were detected in this resume.")

        st.markdown("#### Soft Skills Found")
        if analysis.skills.soft_skills:
            render_skill_chips(analysis.skills.soft_skills, "skill-chip-soft")
        else:
            st.info("No soft skills from data/skills.json were detected in this resume.")

        if analysis.skills.matched_aliases:
            st.markdown("#### Skill Aliases Recognized")
            alias_rows = [
                {"Term in Resume": raw, "Mapped Skill": canonical}
                for raw, canonical in analysis.skills.matched_aliases.items()
            ]
            st.dataframe(alias_rows, width="stretch", hide_index=True)

    with tab_sections:
        for section in (analysis.education, analysis.projects, analysis.experience):
            status_text = f"Detected ({section.detected_via})" if section.found else "Not Detected"
            with st.expander(f"{section.name} — {status_text}", expanded=section.found):
                if section.found and section.lines:
                    st.text("\n".join(section.lines))
                elif section.found:
                    st.caption("Heading was found, but no details were listed underneath it.")
                else:
                    st.caption(
                        f"No {section.name.lower()} section was found in the uploaded text. "
                        "NextStep AI does not invent missing details."
                    )

    with tab_feedback:
        col_left, col_right = st.columns(2)
        with col_left:
            st.markdown("#### Strengths")
            if analysis.strengths:
                for item in analysis.strengths:
                    st.success(item)
            else:
                st.info("Upload a resume with more details to highlight strengths.")

        with col_right:
            st.markdown("#### Missing Information")
            if analysis.missing_information:
                for item in analysis.missing_information:
                    st.warning(item)
            else:
                st.success("All core sections and completeness checks were detected!")

        st.markdown("#### Actionable Improvement Suggestions")
        if analysis.suggestions:
            for idx, tip in enumerate(analysis.suggestions, start=1):
                st.write(f"**{idx}.** {tip}")
        else:
            st.success("Great start! Your resume covers all baseline checks.")


def render_job_matching_section(match_summary: JobMatchingSummary) -> None:
    """Display Section 5: Job Matching Results + Top 10 interactive chart."""
    st.subheader("5. Job Matching Results (Sample Dataset)")
    st.info(
        f"**{match_summary.disclaimer}.** "
        "Matches are calculated locally against `data/jobs.json` using: "
        f"Required Skills (**{MATCH_WEIGHTS['required_skills']:.0f}%**) + "
        f"Preferred Skills (**{MATCH_WEIGHTS['preferred_skills']:.0f}%**) + "
        f"Soft Skills (**{MATCH_WEIGHTS['soft_skills']:.0f}%**) + "
        f"Resume–Job Text Relevance via TF-IDF (**{MATCH_WEIGHTS['text_relevance']:.0f}%**)."
    )

    if not match_summary.has_resume_text or not match_summary.matches:
        st.warning(match_summary.message)
        return

    st.plotly_chart(create_job_match_chart(match_summary, top_n=10), width="stretch")

    top_match = match_summary.matches[0]
    strong_matches = sum(1 for m in match_summary.matches if m.match_percentage >= 60.0)
    k1, k2, k3 = st.columns(3)
    with k1:
        render_metric_card("Jobs Evaluated", str(match_summary.total_jobs_evaluated))
    with k2:
        render_metric_card("Highest Match", f"{top_match.match_percentage:.1f}%", top_match.title)
    with k3:
        render_metric_card("Matches ≥ 60%", str(strong_matches))

    categories = sorted({m.category for m in match_summary.matches})
    f1, f2 = st.columns([2, 1])
    with f1:
        selected_category = st.selectbox("Filter by job category", options=["All Categories"] + categories, index=0)
    with f2:
        min_score = st.slider("Minimum match %", min_value=0, max_value=100, value=0, step=5)

    filtered = [
        m
        for m in match_summary.matches
        if (selected_category == "All Categories" or m.category == selected_category)
        and m.match_percentage >= min_score
    ]

    if not filtered:
        st.warning("No sample jobs match the selected filter criteria. Try lowering the minimum match %.")
        return

    table_rows = [
        {
            "Rank": idx,
            "Job Title": m.title,
            "Category": m.category,
            "Match %": f"{m.match_percentage:.1f}%",
            "Required Matched": f"{len(m.matching_required_skills)} / {len(m.matching_required_skills) + len(m.missing_required_skills)}",
            "Preferred Found": len(m.matching_preferred_skills),
        }
        for idx, m in enumerate(filtered, start=1)
    ]
    with st.expander("View Ranked Match Summary Table", expanded=True):
        st.dataframe(table_rows, width="stretch", hide_index=True)

    st.markdown("#### Detailed Job Match Breakdown")
    for idx, job_match in enumerate(filtered, start=1):
        header = f"#{idx}  {job_match.title} ({job_match.category}) — {job_match.match_percentage:.1f}% Match"
        with st.expander(header, expanded=(idx <= 3)):
            st.progress(job_match.match_percentage / 100.0)
            st.write(f"**Why it matches:** {job_match.explanation}")

            b = job_match.score_breakdown
            b1, b2, b3, b4 = st.columns(4)
            with b1:
                render_metric_card("Required Skills", f"{b['required_skills']:.1f} / {MATCH_WEIGHTS['required_skills']:.0f}")
            with b2:
                render_metric_card("Preferred Skills", f"{b['preferred_skills']:.1f} / {MATCH_WEIGHTS['preferred_skills']:.0f}")
            with b3:
                render_metric_card("Soft Skills", f"{b['soft_skills']:.1f} / {MATCH_WEIGHTS['soft_skills']:.0f}")
            with b4:
                render_metric_card("Text Relevance", f"{b['text_relevance']:.1f} / {MATCH_WEIGHTS['text_relevance']:.0f}")

            s_col1, s_col2 = st.columns(2)
            with s_col1:
                st.markdown("**Matching Skills**")
                if job_match.matching_skills:
                    render_skill_chips(job_match.matching_skills, "skill-chip")
                else:
                    st.caption("No matching skills detected for this role.")

                st.markdown("**Preferred Skills Found**")
                if job_match.matching_preferred_skills:
                    render_skill_chips(job_match.matching_preferred_skills, "skill-chip-preferred")
                else:
                    st.caption("No preferred skills found yet.")

            with s_col2:
                st.markdown("**Missing Required Skills**")
                if job_match.missing_required_skills:
                    render_skill_chips(job_match.missing_required_skills, "skill-chip-missing")
                else:
                    st.success("All required technical skills were found in your resume!")

                st.markdown("**Soft Skills Aligned**")
                if job_match.matching_soft_skills:
                    render_skill_chips(job_match.matching_soft_skills, "skill-chip-soft")
                else:
                    st.caption("No soft skills from this job profile matched yet.")


def _render_recommendation_card(rec: JobRecommendation, rank_label: str = "") -> None:
    """Render one clean student-friendly job recommendation card."""
    badge_color = {
        "Best Matches": "#1D4ED8",
        "Jobs Worth Exploring": "#7C3AED",
        "Beginner-Friendly Opportunities": "#059669",
    }.get(rec.group, "#1D4ED8")

    title_prefix = f"{rank_label} " if rank_label else ""
    safe_title = html.escape(f"{title_prefix}{rec.title}")
    safe_cat = html.escape(rec.category)
    safe_group = html.escape(rec.group)
    safe_exp = html.escape(rec.experience_level)

    with st.container(border=True):
        top_left, top_right = st.columns([3, 1])
        with top_left:
            st.markdown(
                f"""
                <div style="margin-bottom:0.25rem;">
                    <span style="display:inline-block;background:{badge_color};color:#FFFFFF;
                        font-size:0.74rem;font-weight:600;padding:0.18rem 0.65rem;
                        border-radius:999px;margin-right:0.45rem;">{safe_group}</span>
                    <span style="font-size:0.84rem;color:#475569;">{safe_cat} &nbsp;•&nbsp; {safe_exp}</span>
                </div>
                <div style="font-size:1.18rem;font-weight:700;color:#0F172A;">{safe_title}</div>
                """,
                unsafe_allow_html=True,
            )
        with top_right:
            st.metric("Match Score", f"{rec.match_percentage:.1f}%")

        st.progress(rec.match_percentage / 100.0)
        st.write(f"**Why recommended:** {rec.why_recommended}")

        col_match, col_miss = st.columns(2)
        with col_match:
            st.markdown("**Matching Skills**")
            if rec.matching_skills:
                render_skill_chips(rec.matching_skills, "skill-chip")
            else:
                st.caption("No matching skills detected yet.")
        with col_miss:
            st.markdown("**Important Missing Skills**")
            if rec.missing_skills:
                render_skill_chips(rec.missing_skills, "skill-chip-missing")
            else:
                st.success("All listed required skills are present!")


def render_recommendations_section(report: RecommendationReport) -> None:
    """Display Section 6: Personalized Job Recommendations and Career Direction."""
    st.subheader("6. Personalized Job Recommendations")
    st.caption(report.disclaimer)

    if not report.has_resume_text:
        st.warning(report.guidance_message)
        return

    st.markdown(
        f"""
        <div class="score-hero">
            <div class="info-card-label">Recommended Career Direction</div>
            <div class="score-number" style="font-size:1.65rem;">{html.escape(report.career_direction)}</div>
            <div class="score-sub">{html.escape(report.career_direction_reason)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not report.has_suitable_matches:
        st.warning(report.guidance_message)
        return

    if report.is_beginner_profile or not report.best_matches:
        st.info(report.guidance_message)
    else:
        st.success(report.guidance_message)

    st.markdown("#### Top 5 Recommended Jobs")
    for idx, rec in enumerate(report.top_recommendations, start=1):
        _render_recommendation_card(rec, rank_label=f"#{idx}")

    st.markdown("#### Explore by Recommendation Group")
    st.caption(
        f"Grouped without duplicates: Best Matches ({BEST_MATCH_THRESHOLD:.0f}%+), "
        f"Jobs Worth Exploring ({EXPLORE_MIN_THRESHOLD:.0f}%–{BEST_MATCH_THRESHOLD - 0.1:.1f}%), "
        f"and Beginner-Friendly Opportunities (remaining Internship/Fresher roles ≥ {BEGINNER_MIN_THRESHOLD:.0f}%)."
    )

    tab_best, tab_explore, tab_beginner = st.tabs(
        [
            f"Best Matches ({len(report.best_matches)})",
            f"Jobs Worth Exploring ({len(report.worth_exploring)})",
            f"Beginner-Friendly Opportunities ({len(report.beginner_friendly)})",
        ]
    )
    with tab_best:
        if report.best_matches:
            for rec in report.best_matches:
                _render_recommendation_card(rec)
        else:
            st.info("No sample job reached the 65% Best Match threshold yet.")
    with tab_explore:
        if report.worth_exploring:
            for rec in report.worth_exploring:
                _render_recommendation_card(rec)
        else:
            st.info("No additional jobs fell into the 35%–64.9% range outside the other groups.")
    with tab_beginner:
        if report.beginner_friendly:
            for rec in report.beginner_friendly:
                _render_recommendation_card(rec)
        else:
            st.info("No additional Internship or Fresher roles remained outside the higher-match groups.")


def render_skill_gap_section(gap_report: SkillGapReport) -> None:
    """Display Section 7: Skill Gap Analysis, Chart, Roadmap & Local Progress Tracker."""
    st.subheader("7. Skill Gap Analysis & Personalized Learning Roadmap")
    st.caption(gap_report.disclaimer)

    if not gap_report.has_resume_text or not gap_report.has_recommendations:
        st.info(gap_report.guidance_message)
        return

    st.success(gap_report.guidance_message)
    st.caption("Compared against your Top Recommended Roles: " + ", ".join(gap_report.analyzed_job_titles))

    g1, g2, g3, g4 = st.columns(4)
    with g1:
        render_metric_card("Skills Already Matched", str(len(gap_report.existing_skills)))
    with g2:
        render_metric_card("High Priority Gaps", str(len(gap_report.high_priority)))
    with g3:
        render_metric_card("Medium Priority Gaps", str(len(gap_report.medium_priority)))
    with g4:
        render_metric_card("Low Priority (Bonus)", str(len(gap_report.low_priority)))

    st.plotly_chart(create_skill_gap_chart(gap_report), width="stretch")

    if "learned_skills" not in st.session_state:
        st.session_state["learned_skills"] = set()
    learned: set[str] = st.session_state["learned_skills"]

    total_gaps = len(gap_report.gap_items)
    completed_gaps = sum(1 for item in gap_report.gap_items if item.skill in learned)
    if total_gaps > 0:
        pct = completed_gaps / total_gaps
        st.markdown(
            f"**Local Learning Progress:** {completed_gaps} / {total_gaps} gap skill(s) marked as learned ({pct * 100:.0f}%)"
        )
        st.progress(pct)

        p_col1, p_col2, _ = st.columns([1, 1, 2])
        with p_col1:
            export_payload = json.dumps(
                {
                    "app": "NextStep AI",
                    "learned_skills": sorted(learned),
                    "target_roles": gap_report.analyzed_job_titles,
                },
                indent=2,
            )
            st.download_button(
                label="Download Progress (JSON)",
                data=export_payload,
                file_name="nextstep_learning_progress.json",
                mime="application/json",
                width="stretch",
            )
        with p_col2:
            if st.button("Reset Progress", width="stretch"):
                st.session_state["learned_skills"] = set()
                st.rerun()

    tab_overview, tab_roadmap, tab_shared = st.tabs(
        ["Skills Overview", "Learning Roadmap & Tracker", "Shared Skills Across Jobs"]
    )
    with tab_overview:
        c_have, c_req, c_pref = st.columns(3)
        with c_have:
            st.markdown("#### Already Have")
            if gap_report.existing_skills:
                render_skill_chips(gap_report.existing_skills, "skill-chip")
            else:
                st.caption("No overlapping technical skills yet.")
        with c_req:
            st.markdown("#### Missing Required")
            if gap_report.missing_required_skills:
                render_skill_chips(gap_report.missing_required_skills, "skill-chip-missing")
            else:
                st.success("All required skills covered!")
        with c_pref:
            st.markdown("#### Missing Preferred (Bonus)")
            if gap_report.missing_preferred_skills:
                render_skill_chips(gap_report.missing_preferred_skills, "skill-chip-preferred")
            else:
                st.success("All preferred skills covered!")

        if gap_report.gap_items:
            st.markdown("#### Missing Skills Priority Table")
            priority_rows = [
                {
                    "Skill": item.skill,
                    "Priority": item.priority,
                    "Category": item.category_label,
                    "Required By": ", ".join(item.required_in_jobs) or "—",
                    "Preferred By": ", ".join(item.preferred_in_jobs) or "—",
                    "Status": "Learned" if item.skill in learned else "To Learn",
                }
                for item in gap_report.gap_items
            ]
            st.dataframe(priority_rows, width="stretch", hide_index=True)

    with tab_roadmap:
        if not gap_report.roadmap_stages:
            st.success("No missing technical skills found across your top recommended roles!")
        else:
            st.caption(
                "Check off skills below as you practice them. Your progress stays strictly local "
                "inside this browser session (no database needed)."
            )
            for stage in gap_report.roadmap_stages:
                st.markdown(f"#### {stage.stage_name}")
                st.caption(f"**Goal:** {stage.goal}  •  **Tip:** {stage.estimated_focus}")
                for item in stage.skills:
                    is_done = item.skill in learned
                    badge = {"High": "🔴", "Medium": "🟡", "Low": "🟢"}[item.priority]
                    with st.container(border=True):
                        col_chk, col_info = st.columns([1, 4])
                        with col_chk:
                            checked = st.checkbox("Mark learned", value=is_done, key=f"gap_learned_{item.skill}")
                            if checked and item.skill not in learned:
                                st.session_state["learned_skills"].add(item.skill)
                                st.rerun()
                            elif not checked and item.skill in learned:
                                st.session_state["learned_skills"].discard(item.skill)
                                st.rerun()
                        with col_info:
                            title_style = "text-decoration:line-through;color:#64748B;" if checked else "color:#0F172A;"
                            st.markdown(
                                f'<div style="font-size:1.05rem;font-weight:700;{title_style}">'
                                f"{badge} {html.escape(item.skill)} "
                                f'<span style="font-size:0.82rem;font-weight:500;color:#475569;">'
                                f"({html.escape(item.priority)} Priority • {html.escape(item.category_label)})</span></div>",
                                unsafe_allow_html=True,
                            )
                            st.write(f"**Why:** {item.reason}")
                            st.write(f"**Relevant jobs:** {', '.join(item.relevant_jobs)}")
                            st.write(f"**Practice exercise:** {item.practical_exercise}")
                            st.write(f"**Mini-project idea:** {item.project_idea}")

    with tab_shared:
        st.markdown("#### Skills Shared Across 2+ Recommended Jobs")
        if gap_report.shared_skills:
            shared_rows = [
                {
                    "Skill": entry["skill"],
                    "Status": entry["status"],
                    "Jobs Mentioning It": entry["job_count"],
                    "Recommended Roles": ", ".join(entry["relevant_jobs"]),
                }
                for entry in gap_report.shared_skills
            ]
            st.dataframe(shared_rows, width="stretch", hide_index=True)
        else:
            st.info("No skills overlapped across multiple recommended roles for this resume.")


def render_ai_assistant_section(
    analysis: ResumeAnalysisResult,
    match_summary: JobMatchingSummary,
    rec_report: RecommendationReport,
    gap_report: SkillGapReport,
) -> None:
    """Display Section 8: Local AI Career Assistant backed by Ollama (llama3:latest)."""
    st.subheader("8. Local AI Career Assistant (Ollama)")
    st.caption(
        f"Runs strictly locally on `{DEFAULT_OLLAMA_HOST}` using `{DEFAULT_MODEL}`. "
        "Personal contact details (email, phone, links) are excluded from the prompt. "
        "Responses are guidance only — never guarantees of employment."
    )

    ollama_status = check_ollama_status(host=DEFAULT_OLLAMA_HOST, model=DEFAULT_MODEL)
    if ollama_status.status == "ready":
        st.success(f"🟢 {ollama_status.message}")
    elif ollama_status.status == "model_missing":
        st.warning(f"🟡 {ollama_status.message}")
    else:
        st.error(f"🔴 {ollama_status.message}")

    if "ai_chat_history" not in st.session_state:
        st.session_state["ai_chat_history"] = []
    if "ai_draft_question" not in st.session_state:
        st.session_state["ai_draft_question"] = ""

    st.markdown("**Quick Starter Questions**")
    q_cols = st.columns(2)
    for idx, prompt_text in enumerate(SUGGESTED_QUESTIONS):
        with q_cols[idx % 2]:
            if st.button(
                prompt_text,
                key=f"ai_suggested_{idx}",
                width="stretch",
                disabled=(ollama_status.status != "ready"),
            ):
                st.session_state["ai_draft_question"] = prompt_text

    history: list[dict[str, str]] = st.session_state["ai_chat_history"]
    if history:
        st.markdown("#### Conversation")
        for msg in history:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])

    with st.form(key="ai_assistant_form", clear_on_submit=False):
        user_question = st.text_input(
            "Ask a career question based on your resume analysis",
            value=st.session_state["ai_draft_question"],
            placeholder="e.g., Which missing skills should I learn first for my top match?",
            disabled=(ollama_status.status != "ready"),
        )
        btn_ask, btn_clear, _ = st.columns([1, 1, 3])
        with btn_ask:
            submitted = st.form_submit_button(
                "Ask Local AI",
                type="primary",
                width="stretch",
                disabled=(ollama_status.status != "ready"),
            )
        with btn_clear:
            clear_clicked = st.form_submit_button("Clear Chat", width="stretch")

    if clear_clicked:
        st.session_state["ai_chat_history"] = []
        st.session_state["ai_draft_question"] = ""
        st.rerun()

    if submitted:
        st.session_state["ai_draft_question"] = ""
        context = build_career_context(analysis, match_summary, rec_report, gap_report)
        with st.spinner(f"Thinking locally with {DEFAULT_MODEL}..."):
            reply = ask_career_assistant(
                question=user_question,
                context=context,
                history=history,
                model=DEFAULT_MODEL,
                host=DEFAULT_OLLAMA_HOST,
            )
        if reply.success:
            updated = list(history) + [
                {"role": "user", "content": user_question.strip()},
                {"role": "assistant", "content": reply.answer},
            ]
            st.session_state["ai_chat_history"] = updated[-MAX_HISTORY_MESSAGES:]
            st.rerun()
        else:
            st.warning(reply.error_message)

    with st.expander("View Privacy-Safe Context Sent to Local Ollama", expanded=False):
        st.text(build_career_context(analysis, match_summary, rec_report, gap_report))


def render_pdf_report_page(
    parse_result: ResumeParseResult,
    analysis: ResumeAnalysisResult,
    match_summary: JobMatchingSummary,
    rec_report: RecommendationReport,
    gap_report: SkillGapReport,
) -> None:
    """Dedicated PDF export page with report summary preview and privacy note."""
    render_banner(
        "PDF REPORT EXPORT (REPORTLAB)",
        "Generate a clean, downloadable career analysis report strictly in memory — no files saved to disk.",
    )

    learned = st.session_state.get("learned_skills", set())
    pdf_bytes = generate_pdf_report(
        parse_result=parse_result,
        analysis=analysis,
        match_summary=match_summary,
        rec_report=rec_report,
        gap_report=gap_report,
        learned_skills=learned,
    )

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_metric_card("Report Format", "PDF (A4)")
    with c2:
        render_metric_card("Report Size", f"{len(pdf_bytes) / 1024:.1f} KB")
    with c3:
        render_metric_card("Quality Score", f"{analysis.total_score} / 100")
    with c4:
        render_metric_card("Privacy Mode", "In-Memory Only")

    st.success(
        "Your ReportLab PDF report is ready! Raw email addresses, phone numbers, and personal "
        "profile links are excluded, and nothing is written to disk automatically."
    )

    st.download_button(
        label="📥 Download NextStep AI PDF Report",
        data=pdf_bytes,
        file_name="NextStep_AI_Career_Report.pdf",
        mime="application/pdf",
        type="primary",
        width="stretch",
    )

    st.markdown("#### What's Included in Your Report")
    st.markdown(
        f"""
        - **Resume Summary:** File name (`{parse_result.filename}`), file type, size, word count, and quality score (`{analysis.total_score}/100 — {analysis.rating}`).
        - **Score Breakdown:** Itemized rubric table *(explicitly labeled not an official ATS score)*.
        - **Detected Skills & Sections:** Technical skills by category, soft skills, and core section checklist.
        - **Feedback & Suggestions:** Evidence-based strengths, missing sections, and improvement steps.
        - **Top 5 Recommended Jobs & Career Direction:** `{rec_report.career_direction}` and sample role matches.
        - **Skill Gap Priorities & Roadmap:** High, Medium, and Low priority gaps reflecting your current local learning tracker ({len(learned)} skill(s) marked learned).
        - **Responsible AI & Privacy Notice:** Local processing statement and non-guarantee disclaimer.
        """
    )


def main() -> None:
    """Main entry point for the NextStep AI multi-page dashboard."""
    st.set_page_config(
        page_title="NextStep AI — AI Resume Analyzer & Career Dashboard",
        page_icon="🚀",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    load_custom_styles()
    # Apply any pending page redirect BEFORE render_sidebar() instantiates st.radio(key="nav_page")
    apply_pending_navigation()

    bundle = st.session_state.get("active_resume_data")
    has_bundle = bundle is not None
    selected_page = render_sidebar(has_active_resume=has_bundle)

    if not has_bundle:
        render_welcome_upload_page()
        return

    parse_result: ResumeParseResult = bundle["parse_result"]
    if not parse_result.success:
        render_upload_and_text_section(parse_result)
        return

    analysis: ResumeAnalysisResult = bundle["analysis"]
    match_summary: JobMatchingSummary = bundle["match_summary"]
    rec_report: RecommendationReport = bundle["rec_report"]
    gap_report: SkillGapReport = bundle["gap_report"]

    if selected_page == NAV_PAGES[0]:
        render_overview_dashboard(parse_result, analysis, match_summary, rec_report, gap_report)
    elif selected_page == NAV_PAGES[1]:
        render_upload_and_text_section(parse_result)
    elif selected_page == NAV_PAGES[2]:
        render_banner(
            "SECTION 4 • RESUME ANALYSIS",
            "Transparent quality scoring, categorized skills, detected sections, and evidence-based suggestions.",
        )
        render_analysis_section(analysis)
    elif selected_page == NAV_PAGES[3]:
        render_banner(
            "SECTION 5 • JOB MATCHING ENGINE",
            "Ranked comparison across 26 sample entry-level roles using canonical skills and TF-IDF relevance.",
        )
        render_job_matching_section(match_summary)
    elif selected_page == NAV_PAGES[4]:
        render_banner(
            "SECTION 6 • JOB RECOMMENDATIONS",
            "Student-friendly career direction, Top 5 recommendations, and duplicate-free role groups.",
        )
        render_recommendations_section(rec_report)
    elif selected_page == NAV_PAGES[5]:
        render_banner(
            "SECTION 7 • SKILL GAP & ROADMAP",
            "Prioritized learning roadmap with practical exercises and a local session progress tracker.",
        )
        render_skill_gap_section(gap_report)
    elif selected_page == NAV_PAGES[6]:
        render_banner(
            "SECTION 8 • LOCAL AI CAREER ASSISTANT",
            "Chat strictly locally with Ollama (llama3:latest) grounded in your verified analysis results.",
        )
        render_ai_assistant_section(analysis, match_summary, rec_report, gap_report)
    elif selected_page == NAV_PAGES[7]:
        render_pdf_report_page(parse_result, analysis, match_summary, rec_report, gap_report)


if __name__ == "__main__":
    main()
