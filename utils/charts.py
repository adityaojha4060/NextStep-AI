# ==============================================================================
# NextStep AI — Interactive Plotly Dashboard Charts (utils/charts.py)
# ==============================================================================
# Phase 9: Professional Streamlit Dashboard Visualizations
#
# Purpose:
#   - Provide clean, interactive Plotly charts matching NextStep AI's
#     blue-and-white design palette.
#   - Use ONLY actual data from Phases 4–7 (never fabricate scores or skills).
#   - Handle empty or minimal resumes gracefully without crashing.
# ==============================================================================

from __future__ import annotations

import plotly.graph_objects as go

from modules.job_matcher import JobMatchingSummary
from modules.resume_analyzer import ResumeAnalysisResult
from modules.skill_extractor import format_category_label
from modules.skill_gap import SkillGapReport


# --- Consistent NextStep AI Palette ---
NAVY = "#0F2B5B"
BLUE_PRIMARY = "#2563EB"
BLUE_DARK = "#1E3A8A"
BLUE_LIGHT = "#93C5FD"
SLATE_LIGHT = "#E2E8F0"
SLATE_TEXT = "#475569"
GREEN = "#10B981"
AMBER = "#F59E0B"
RED = "#EF4444"
PURPLE = "#7C3AED"


def _apply_base_layout(fig: go.Figure, title: str, height: int = 340) -> go.Figure:
    """Apply clean typography, margins, and white card styling to a figure."""
    fig.update_layout(
        title=dict(
            text=title,
            font=dict(size=15, color=NAVY, family="Segoe UI, Inter, sans-serif"),
            x=0.01,
            xanchor="left",
        ),
        height=height,
        margin=dict(l=20, r=20, t=54, b=28),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font=dict(color="#1E293B", family="Segoe UI, Inter, sans-serif", size=12),
    )
    return fig


def _empty_state_figure(title: str, message: str, height: int = 320) -> go.Figure:
    """Return a clean placeholder figure when no data is available yet."""
    fig = go.Figure()
    fig.add_annotation(
        text=message,
        xref="paper",
        yref="paper",
        x=0.5,
        y=0.5,
        showarrow=False,
        font=dict(size=13, color=SLATE_TEXT),
        align="center",
    )
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return _apply_base_layout(fig, title, height=height)


def create_score_gauge(analysis: ResumeAnalysisResult) -> go.Figure:
    """Build a 0–100 radial gauge for the transparent Resume Quality Score."""
    score = max(0, min(100, int(analysis.total_score)))
    if score >= 80:
        bar_color = GREEN
    elif score >= 60:
        bar_color = BLUE_PRIMARY
    elif score >= 35:
        bar_color = AMBER
    else:
        bar_color = RED

    fig = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=score,
            number={"suffix": " / 100", "font": {"size": 30, "color": NAVY}},
            title={
                "text": f"{analysis.rating}<br><span style='font-size:11px;color:#64748B;'>Not an official ATS score</span>",
                "font": {"size": 15, "color": BLUE_DARK},
            },
            gauge={
                "axis": {"range": [0, 100], "tickwidth": 1, "tickcolor": SLATE_TEXT},
                "bar": {"color": bar_color, "thickness": 0.28},
                "bgcolor": "#F8FAFC",
                "borderwidth": 1,
                "bordercolor": "#DCE5F2",
                "steps": [
                    {"range": [0, 35], "color": "#FEE2E2"},
                    {"range": [35, 60], "color": "#FEF3C7"},
                    {"range": [60, 80], "color": "#DBEAFE"},
                    {"range": [80, 100], "color": "#D1FAE5"},
                ],
            },
        )
    )
    return _apply_base_layout(fig, "Resume Quality Score", height=320)


def create_score_breakdown_chart(analysis: ResumeAnalysisResult) -> go.Figure:
    """Horizontal bar chart comparing earned points vs maximum points per criterion."""
    items = list(analysis.score_breakdown.values())
    if not items:
        return _empty_state_figure("Score Breakdown", "No score breakdown data available.")

    # Reverse so the first criterion appears at the top
    items_rev = list(reversed(items))
    labels = [item.label for item in items_rev]
    earned = [item.score for item in items_rev]
    maximum = [item.max_score for item in items_rev]

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            y=labels,
            x=maximum,
            name="Max Points",
            orientation="h",
            marker=dict(color=SLATE_LIGHT, line=dict(width=0)),
            hovertemplate="%{y}: max %{x} pts<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            y=labels,
            x=earned,
            name="Earned",
            orientation="h",
            marker=dict(color=BLUE_PRIMARY),
            text=[f"{e}/{m}" for e, m in zip(earned, maximum)],
            textposition="auto",
            hovertemplate="%{y}: <b>%{x}</b> pts earned<extra></extra>",
        )
    )
    fig.update_layout(
        barmode="overlay",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0),
        xaxis=dict(title="Points", gridcolor="#EEF2F6", range=[0, max(maximum) + 4]),
        yaxis=dict(title="", automargin=True),
    )
    return _apply_base_layout(fig, "Quality Score Breakdown (Earned vs Max)", height=340)


def create_skills_balance_chart(analysis: ResumeAnalysisResult) -> go.Figure:
    """Donut chart comparing Technical Skills vs Soft Skills counts."""
    tech_count = len(analysis.skills.technical_skills)
    soft_count = len(analysis.skills.soft_skills)
    total = tech_count + soft_count

    if total == 0:
        return _empty_state_figure(
            "Technical vs Soft Skills",
            "No recognized skills detected yet.<br>Upload a resume listing your skills.",
            height=320,
        )

    fig = go.Figure(
        data=[
            go.Pie(
                labels=["Technical Skills", "Soft Skills"],
                values=[tech_count, soft_count],
                hole=0.58,
                marker=dict(colors=[BLUE_PRIMARY, GREEN]),
                textinfo="label+value",
                hovertemplate="%{label}: <b>%{value}</b> (%{percent})<extra></extra>",
            )
        ]
    )
    fig.add_annotation(
        text=f"<b>{total}</b><br><span style='font-size:11px;color:#64748B;'>Total</span>",
        x=0.5,
        y=0.5,
        showarrow=False,
        font=dict(size=18, color=NAVY),
    )
    fig.update_layout(showlegend=False)
    return _apply_base_layout(fig, "Technical vs Soft Skills", height=320)


def create_skills_by_category_chart(analysis: ResumeAnalysisResult) -> go.Figure:
    """Horizontal bar chart of detected technical skills grouped by category."""
    cat_map = analysis.skills.skills_by_category
    if not cat_map:
        return _empty_state_figure(
            "Technical Skills by Category",
            "No categorized technical skills found in this resume.",
            height=340,
        )

    sorted_cats = sorted(cat_map.items(), key=lambda pair: (len(pair[1]), pair[0]))
    labels = [format_category_label(key) for key, _ in sorted_cats]
    counts = [len(vals) for _, vals in sorted_cats]
    hover_lists = [", ".join(vals) for _, vals in sorted_cats]

    fig = go.Figure(
        go.Bar(
            y=labels,
            x=counts,
            orientation="h",
            marker=dict(color=BLUE_DARK),
            text=counts,
            textposition="outside",
            customdata=hover_lists,
            hovertemplate="%{y}: <b>%{x}</b> skill(s)<br>%{customdata}<extra></extra>",
        )
    )
    fig.update_layout(
        xaxis=dict(title="Skill Count", gridcolor="#EEF2F6", dtick=1, range=[0, max(counts) + 1.5]),
        yaxis=dict(title="", automargin=True),
    )
    return _apply_base_layout(fig, "Technical Skills by Category", height=340)


def create_job_match_chart(
    match_summary: JobMatchingSummary,
    top_n: int = 10,
) -> go.Figure:
    """Ranked horizontal bar chart comparing top matched roles from data/jobs.json."""
    if not match_summary.has_resume_text or not match_summary.matches:
        return _empty_state_figure(
            "Top Job Match Comparison",
            "No job match scores available yet.",
            height=360,
        )

    top_items = list(reversed(match_summary.matches[:top_n]))
    titles = [m.title for m in top_items]
    scores = [m.match_percentage for m in top_items]
    colors = [
        GREEN if s >= 65 else (BLUE_PRIMARY if s >= 35 else BLUE_LIGHT)
        for s in scores
    ]
    hover_details = [
        (
            f"<b>{m.title}</b> ({m.category})<br>"
            f"Overall Match: <b>{m.match_percentage:.1f}%</b><br>"
            f"Required: {m.score_breakdown.get('required_skills', 0):.1f} / 55 | "
            f"Preferred: {m.score_breakdown.get('preferred_skills', 0):.1f} / 20<br>"
            f"Soft: {m.score_breakdown.get('soft_skills', 0):.1f} / 10 | "
            f"Text Relevance: {m.score_breakdown.get('text_relevance', 0):.1f} / 15"
        )
        for m in top_items
    ]

    fig = go.Figure(
        go.Bar(
            y=titles,
            x=scores,
            orientation="h",
            marker=dict(color=colors),
            text=[f"{s:.1f}%" for s in scores],
            textposition="outside",
            hovertext=hover_details,
            hovertemplate="%{hovertext}<extra></extra>",
        )
    )
    fig.update_layout(
        xaxis=dict(title="Match % (Sample Estimate)", range=[0, 108], gridcolor="#EEF2F6"),
        yaxis=dict(title="", automargin=True),
    )
    return _apply_base_layout(fig, f"Top {len(top_items)} Job Match Comparison (%)", height=390)


def create_skill_gap_chart(gap_report: SkillGapReport) -> go.Figure:
    """Bar chart comparing matched skills vs High, Medium, and Low priority gaps."""
    if not gap_report.has_resume_text or not gap_report.has_recommendations:
        return _empty_state_figure(
            "Skill Gap Overview",
            "Upload a resume with matching skills to visualize skill gaps.",
            height=330,
        )

    labels = ["Already Matched", "High Priority Gaps", "Medium Priority Gaps", "Low Priority (Bonus)"]
    values = [
        len(gap_report.existing_skills),
        len(gap_report.high_priority),
        len(gap_report.medium_priority),
        len(gap_report.low_priority),
    ]
    colors = [GREEN, RED, AMBER, PURPLE]

    fig = go.Figure(
        go.Bar(
            x=labels,
            y=values,
            marker=dict(color=colors),
            text=values,
            textposition="outside",
            hovertemplate="%{x}: <b>%{y}</b> skill(s)<extra></extra>",
        )
    )
    max_val = max(values) if values else 1
    fig.update_layout(
        yaxis=dict(title="Number of Skills", gridcolor="#EEF2F6", dtick=max(1, max_val // 5), range=[0, max_val + 3]),
        xaxis=dict(title=""),
    )
    return _apply_base_layout(fig, "Skill Gap Overview (Top Recommended Roles)", height=330)
