# ==============================================================================
# NextStep AI — In-Memory PDF Report Generator (utils/pdf_report.py)
# ==============================================================================
# Phase 9: Downloadable Career Analysis Report using ReportLab
#
# Purpose:
#   - Build a clean, professional, blue-and-white PDF report strictly IN MEMORY
#     (BytesIO -> bytes) for direct browser download via st.download_button.
#   - Never automatically saves personal resume reports to disk.
#   - Uses ONLY actual results from Phases 2, 4, 5, 6, and 7 (never fabricates
#     candidate skills, experience, education, scores, or job guarantees).
#   - Excludes/scrubs raw email addresses, phone numbers, and personal URLs.
# ==============================================================================

from __future__ import annotations

from datetime import datetime
import io
import re
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from modules.job_matcher import JobMatchingSummary
from modules.recommendation import RecommendationReport
from modules.resume_analyzer import ResumeAnalysisResult
from modules.resume_parser import ResumeParseResult
from modules.skill_extractor import format_category_label
from modules.skill_gap import SkillGapReport


# --- NextStep AI Brand Colors ---
NAVY = colors.HexColor("#0F2B5B")
BLUE = colors.HexColor("#1D4ED8")
BLUE_SOFT = colors.HexColor("#EFF6FF")
SLATE = colors.HexColor("#334155")
MUTED = colors.HexColor("#64748B")
BORDER = colors.HexColor("#CBD5E1")
ROW_ALT = colors.HexColor("#F8FAFC")

# --- Privacy Scrubbers (no emails, phones, or personal URLs in exported PDF) ---
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(
    r"(?:\+?\d{1,3}[\s-]+)?(?:\d{5}[\s-]\d{5}|\(?\d{3}\)?[\s-]\d{3}[\s-]\d{4}|\d{10})\b"
)
_URL_RE = re.compile(r"https?://\S+|(?:www\.|github\.com/|linkedin\.com/)\S+", re.IGNORECASE)


def _safe_text(value: str) -> str:
    """Scrub personal contact details and XML-escape text for ReportLab Paragraphs."""
    if not value:
        return ""
    cleaned = _EMAIL_RE.sub("[redacted-email]", str(value))
    cleaned = _PHONE_RE.sub("[redacted-phone]", cleaned)
    cleaned = _URL_RE.sub("[redacted-link]", cleaned)
    return xml_escape(cleaned)


def _build_styles() -> dict[str, ParagraphStyle]:
    """Create consistent typography styles for the PDF report."""
    base = getSampleStyleSheet()
    return {
        "brand": ParagraphStyle(
            "NSBrand",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=22,
            leading=26,
            textColor=colors.white,
            alignment=0,
        ),
        "tagline": ParagraphStyle(
            "NSTagline",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=10,
            leading=14,
            textColor=colors.HexColor("#DBEAFE"),
        ),
        "h2": ParagraphStyle(
            "NSH2",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=13,
            leading=17,
            textColor=NAVY,
            spaceBefore=12,
            spaceAfter=5,
        ),
        "body": ParagraphStyle(
            "NSBody",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.2,
            leading=13,
            textColor=SLATE,
            spaceAfter=4,
        ),
        "small": ParagraphStyle(
            "NSSmall",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.0,
            leading=11,
            textColor=MUTED,
        ),
        "cell": ParagraphStyle(
            "NSCell",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.4,
            leading=11,
            textColor=SLATE,
        ),
        "cell_bold": ParagraphStyle(
            "NSCellBold",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.4,
            leading=11,
            textColor=NAVY,
        ),
        "header_cell": ParagraphStyle(
            "NSHeaderCell",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.4,
            leading=11,
            textColor=colors.white,
        ),
    }


def _styled_table(
    rows: list[list],
    col_widths: list[float],
    header_bg=NAVY,
) -> Table:
    """Create a neatly formatted blue-and-white ReportLab Table."""
    table = Table(rows, colWidths=col_widths, repeatRows=1)
    style_cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), header_bg),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
    ]
    for row_idx in range(1, len(rows)):
        bg = ROW_ALT if row_idx % 2 == 0 else colors.white
        style_cmds.append(("BACKGROUND", (0, row_idx), (-1, row_idx), bg))
    table.setStyle(TableStyle(style_cmds))
    return table


def _draw_page_footer(canvas, doc) -> None:
    """Add a subtle privacy note and page number to every page."""
    canvas.saveState()
    page_w, _ = A4
    canvas.setStrokeColor(BORDER)
    canvas.setLineWidth(0.5)
    canvas.line(1.6 * cm, 1.45 * cm, page_w - 1.6 * cm, 1.45 * cm)
    canvas.setFont("Helvetica", 7.8)
    canvas.setFillColor(MUTED)
    canvas.drawString(
        1.6 * cm,
        1.0 * cm,
        "NextStep AI — Local Career Analysis Report (not an official ATS score or job guarantee)",
    )
    canvas.drawRightString(page_w - 1.6 * cm, 1.0 * cm, f"Page {doc.page}")
    canvas.restoreState()


def generate_pdf_report(
    parse_result: ResumeParseResult,
    analysis: ResumeAnalysisResult,
    match_summary: JobMatchingSummary,
    rec_report: RecommendationReport,
    gap_report: SkillGapReport,
    learned_skills: set[str] | None = None,
) -> bytes:
    """Generate a complete NextStep AI career report PDF strictly in memory.

    Returns:
        Raw PDF bytes ready for Streamlit's st.download_button().
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=1.6 * cm,
        rightMargin=1.6 * cm,
        topMargin=1.4 * cm,
        bottomMargin=1.9 * cm,
        title="NextStep AI Career Analysis Report",
        author="NextStep AI",
    )
    content_width = A4[0] - 3.2 * cm
    styles = _build_styles()
    story: list = []
    learned = set(learned_skills or set())

    # 1. Branded Header Banner
    banner_table = Table(
        [
            [
                Paragraph("NextStep AI — Career Analysis Report", styles["brand"]),
            ],
            [
                Paragraph(
                    "Your Skills. Your Future. Your Next Step.  |  Generated locally on "
                    + datetime.now().strftime("%Y-%m-%d %H:%M"),
                    styles["tagline"],
                )
            ],
        ],
        colWidths=[content_width],
    )
    banner_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), NAVY),
                ("LEFTPADDING", (0, 0), (-1, -1), 16),
                ("RIGHTPADDING", (0, 0), (-1, -1), 16),
                ("TOPPADDING", (0, 0), (-1, 0), 14),
                ("BOTTOMPADDING", (0, -1), (-1, -1), 12),
                ("TOPPADDING", (0, 1), (-1, 1), 2),
            ]
        )
    )
    story.append(banner_table)
    story.append(Spacer(1, 10))

    # 2. Resume Summary Metadata (raw contact info intentionally omitted)
    safe_filename = _safe_text(parse_result.filename or "Uploaded Resume")
    meta_rows = [
        [
            Paragraph("File Name", styles["header_cell"]),
            Paragraph("Type / Size", styles["header_cell"]),
            Paragraph("Words", styles["header_cell"]),
            Paragraph("Quality Score", styles["header_cell"]),
        ],
        [
            Paragraph(safe_filename, styles["cell"]),
            Paragraph(
                _safe_text(f"{parse_result.file_type or 'N/A'}  •  {parse_result.file_size_display}"),
                styles["cell"],
            ),
            Paragraph(str(analysis.word_count), styles["cell"]),
            Paragraph(
                _safe_text(f"{analysis.total_score} / 100 ({analysis.rating})"),
                styles["cell_bold"],
            ),
        ],
    ]
    story.append(
        _styled_table(
            meta_rows,
            [content_width * 0.38, content_width * 0.24, content_width * 0.14, content_width * 0.24],
            header_bg=BLUE,
        )
    )
    story.append(Spacer(1, 4))
    story.append(
        Paragraph(
            "<b>Note on Privacy:</b> Raw email addresses, phone numbers, and personal profile links "
            "are intentionally excluded from this report. This PDF was generated locally in memory.",
            styles["small"],
        )
    )

    # 3. Resume Quality Score Breakdown
    story.append(Paragraph("1. Resume Quality Score Breakdown", styles["h2"]))
    story.append(
        Paragraph(
            "<i>NextStep AI Resume Quality Score (transparent rule-based estimate — not an official ATS score).</i>",
            styles["small"],
        )
    )
    story.append(Spacer(1, 4))
    score_rows = [
        [
            Paragraph("Criterion", styles["header_cell"]),
            Paragraph("Score", styles["header_cell"]),
            Paragraph("Explanation", styles["header_cell"]),
        ]
    ]
    for item in analysis.score_breakdown.values():
        score_rows.append(
            [
                Paragraph(_safe_text(item.label), styles["cell_bold"]),
                Paragraph(f"{item.score} / {item.max_score}", styles["cell"]),
                Paragraph(_safe_text(item.explanation), styles["cell"]),
            ]
        )
    story.append(
        _styled_table(score_rows, [content_width * 0.28, content_width * 0.14, content_width * 0.58])
    )

    # 4. Detected Skills & Sections
    story.append(Paragraph("2. Detected Skills & Resume Sections", styles["h2"]))
    if analysis.skills.skills_by_category:
        cat_rows = [
            [Paragraph("Category", styles["header_cell"]), Paragraph("Technical Skills Found", styles["header_cell"])]
        ]
        for cat_key, skills_list in analysis.skills.skills_by_category.items():
            cat_rows.append(
                [
                    Paragraph(_safe_text(format_category_label(cat_key)), styles["cell_bold"]),
                    Paragraph(_safe_text(", ".join(skills_list)), styles["cell"]),
                ]
            )
        story.append(_styled_table(cat_rows, [content_width * 0.30, content_width * 0.70]))
    else:
        story.append(Paragraph("No technical skills from data/skills.json were detected in this resume.", styles["body"]))

    story.append(Spacer(1, 5))
    soft_text = ", ".join(analysis.skills.soft_skills) if analysis.skills.soft_skills else "None detected"
    story.append(Paragraph(f"<b>Soft Skills:</b> {_safe_text(soft_text)}", styles["body"]))
    story.append(
        Paragraph(
            f"<b>Core Sections Detected:</b> "
            f"Education: {'Yes' if analysis.education.found else 'No'}  |  "
            f"Projects: {'Yes' if analysis.projects.found else 'No'}  |  "
            f"Experience/Internships: {'Yes' if analysis.experience.found else 'No'}  |  "
            f"Summary/Objective: {'Yes' if analysis.summary_found else 'No'}  |  "
            f"Certifications: {'Yes' if analysis.certifications_found else 'No'}",
            styles["body"],
        )
    )

    # 5. Strengths, Missing Info & Suggestions
    story.append(Paragraph("3. Feedback & Improvement Suggestions", styles["h2"]))
    if analysis.strengths:
        story.append(Paragraph("<b>Strengths:</b>", styles["body"]))
        for line in analysis.strengths:
            story.append(Paragraph(f"• {_safe_text(line)}", styles["body"]))
    if analysis.missing_information:
        story.append(Paragraph("<b>Missing Information:</b>", styles["body"]))
        for line in analysis.missing_information:
            story.append(Paragraph(f"• {_safe_text(line)}", styles["body"]))
    if analysis.suggestions:
        story.append(Paragraph("<b>Actionable Suggestions:</b>", styles["body"]))
        for line in analysis.suggestions:
            story.append(Paragraph(f"• {_safe_text(line)}", styles["body"]))

    # 6. Top 5 Recommended Jobs & Career Direction
    story.append(Paragraph("4. Career Direction & Top Recommended Jobs", styles["h2"]))
    story.append(
        Paragraph(
            f"<b>Recommended Career Direction:</b> {_safe_text(rec_report.career_direction)}<br/>"
            f"{_safe_text(rec_report.career_direction_reason)}",
            styles["body"],
        )
    )
    if rec_report.top_recommendations:
        job_rows = [
            [
                Paragraph("Rank", styles["header_cell"]),
                Paragraph("Job Title & Category", styles["header_cell"]),
                Paragraph("Group", styles["header_cell"]),
                Paragraph("Match", styles["header_cell"]),
                Paragraph("Missing Required Skills", styles["header_cell"]),
            ]
        ]
        for idx, rec in enumerate(rec_report.top_recommendations, start=1):
            missing_txt = ", ".join(rec.missing_skills[:5]) if rec.missing_skills else "None"
            job_rows.append(
                [
                    Paragraph(f"#{idx}", styles["cell_bold"]),
                    Paragraph(_safe_text(f"{rec.title}\n({rec.category})"), styles["cell"]),
                    Paragraph(_safe_text(rec.group), styles["cell"]),
                    Paragraph(f"{rec.match_percentage:.1f}%", styles["cell_bold"]),
                    Paragraph(_safe_text(missing_txt), styles["cell"]),
                ]
            )
        story.append(
            _styled_table(
                job_rows,
                [
                    content_width * 0.08,
                    content_width * 0.28,
                    content_width * 0.21,
                    content_width * 0.11,
                    content_width * 0.32,
                ],
            )
        )
    else:
        story.append(Paragraph(_safe_text(rec_report.guidance_message), styles["body"]))

    story.append(Spacer(1, 3))
    story.append(
        Paragraph(
            f"<i>Evaluated {match_summary.total_jobs_evaluated} sample entry-level job profiles from data/jobs.json.</i>",
            styles["small"],
        )
    )

    # 7. Skill Gap Analysis & Learning Roadmap Summary
    story.append(Paragraph("5. Skill Gap Priorities & Learning Roadmap", styles["h2"]))
    if gap_report.has_recommendations and gap_report.gap_items:
        story.append(Paragraph(_safe_text(gap_report.guidance_message), styles["body"]))
        gap_rows = [
            [
                Paragraph("Skill", styles["header_cell"]),
                Paragraph("Priority", styles["header_cell"]),
                Paragraph("Relevant Recommended Roles", styles["header_cell"]),
                Paragraph("Status", styles["header_cell"]),
            ]
        ]
        for item in gap_report.gap_items[:18]:
            status = "Learned" if item.skill in learned else "To Learn"
            gap_rows.append(
                [
                    Paragraph(_safe_text(item.skill), styles["cell_bold"]),
                    Paragraph(_safe_text(item.priority), styles["cell"]),
                    Paragraph(_safe_text(", ".join(item.relevant_jobs[:3])), styles["cell"]),
                    Paragraph(status, styles["cell"]),
                ]
            )
        story.append(
            _styled_table(
                gap_rows,
                [content_width * 0.24, content_width * 0.13, content_width * 0.49, content_width * 0.14],
            )
        )
        if len(gap_report.gap_items) > 18:
            story.append(
                Paragraph(
                    f"<i>Showing top 18 of {len(gap_report.gap_items)} prioritized skill gaps. View the full list inside the dashboard.</i>",
                    styles["small"],
                )
            )
    else:
        story.append(Paragraph(_safe_text(gap_report.guidance_message), styles["body"]))

    # 8. Privacy & Responsible AI Disclaimer Box
    story.append(Spacer(1, 10))
    story.append(HRFlowable(width="100%", thickness=0.6, color=BORDER))
    story.append(Spacer(1, 6))
    disclaimer_box = Table(
        [
            [
                Paragraph(
                    "<b>Privacy &amp; Responsible AI Disclaimer:</b> "
                    "All resume parsing, skill extraction, job matching, and recommendation steps run "
                    "locally inside NextStep AI without sending resumes to external services. "
                    "Quality scores are transparent estimates — <b>not</b> official employer ATS scores. "
                    "Job recommendations and learning roadmaps are based on sample entry-level job "
                    "profiles and <b>do not guarantee employment or job placement</b>. "
                    "No candidate skills, education, or experience were fabricated.",
                    styles["small"],
                )
            ]
        ],
        colWidths=[content_width],
    )
    disclaimer_box.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), BLUE_SOFT),
                ("BOX", (0, 0), (-1, -1), 0.6, BLUE),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(disclaimer_box)

    doc.build(story, onFirstPage=_draw_page_footer, onLaterPages=_draw_page_footer)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes
