# ==============================================================================
# NextStep AI — Skill Gap Analysis & Learning Roadmap (modules/skill_gap.py)
# ==============================================================================
# Phase 7: Skill Gap Analysis and Personalized Learning Roadmap
#
# Purpose:
#   - Compare a candidate's current skills against their Top 5 recommended jobs.
#   - Identify:
#       * Existing skills already matching those target roles
#       * Missing required technical skills
#       * Missing preferred technical skills
#       * Shared skills appearing across 2+ recommended jobs
#   - Prioritize every missing skill transparently:
#       * High Priority   -> Required by 2 or more recommended jobs
#       * Medium Priority -> Required by 1 recommended job
#       * Low Priority    -> Preferred / bonus skill only
#   - Generate a beginner-friendly, ordered learning roadmap with practical
#     exercises and small portfolio project ideas suitable for students.
#
# Privacy & Honesty Note:
#   - Uses only local datasets (data/jobs.json, data/skills.json).
#   - No paid APIs, no external calls, no database required.
#   - Completing a learning roadmap builds practical readiness, but does NOT
#     guarantee employment or job placement.
# ==============================================================================

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from modules.job_matcher import JobMatchResult, JobMatchingSummary
from modules.recommendation import RecommendationReport
from modules.resume_analyzer import ResumeAnalysisResult
from modules.skill_extractor import format_category_label, load_skills_data


SKILL_GAP_DISCLAIMER = (
    "This skill gap roadmap is a beginner-friendly study guide based on sample "
    "job profiles. Completing it strengthens your skills, but does not guarantee employment."
)

# --- Curated beginner-friendly exercises & mini-projects for common skills ---
SKILL_LEARNING_GUIDE: dict[str, tuple[str, str]] = {
    "Python": (
        "Write small scripts practicing lists, dicts, functions, file reading, and error handling.",
        "Build a CLI To-Do List or Expense Tracker saved to a local JSON file.",
    ),
    "Java": (
        "Practice Core Java classes, inheritance, collections (ArrayList/HashMap), and exceptions.",
        "Build a console-based Student Grade Manager using OOP concepts.",
    ),
    "JavaScript": (
        "Practice DOM manipulation, array methods (map/filter/reduce), promises, and fetch().",
        "Create an interactive Quiz App or Weather Card using public sample JSON.",
    ),
    "TypeScript": (
        "Convert a small JavaScript file to TypeScript by adding interfaces and strict types.",
        "Build a strongly typed Task Tracker component with typed props and filters.",
    ),
    "HTML": (
        "Practice semantic tags (<header>, <main>, <section>, <form>) and accessible labels.",
        "Design a clean single-page personal resume webpage.",
    ),
    "CSS": (
        "Practice Flexbox, CSS Grid, spacing, typography, and mobile media queries.",
        "Style a responsive portfolio landing page that adapts cleanly to phone screens.",
    ),
    "Responsive Design": (
        "Rebuild a fixed layout using relative units (rem, %, flex-wrap) and breakpoints.",
        "Create a mobile-first pricing or project showcase grid.",
    ),
    "React": (
        "Practice functional components, props, useState, useEffect, and conditional rendering.",
        "Build a searchable Book/Movie Explorer UI with filter buttons.",
    ),
    "Next.js": (
        "Build a small multi-page app using file-based routing and shared layouts.",
        "Create a simple personal developer blog reading local Markdown posts.",
    ),
    "Tailwind CSS": (
        "Recreate a card layout and navbar using utility classes for spacing and hover states.",
        "Style a clean job-board card dashboard with responsive breakpoints.",
    ),
    "Node.js": (
        "Practice reading files, handling HTTP requests, and managing packages with npm.",
        "Build a basic JSON-serving notes HTTP server locally.",
    ),
    "Express.js": (
        "Create GET, POST, PUT, and DELETE routes with simple validation middleware.",
        "Build a local REST API for managing student study tasks.",
    ),
    "FastAPI": (
        "Define typed Pydantic request/response models and inspect automatic /docs Swagger UI.",
        "Create a 4-endpoint Books REST API tested directly inside FastAPI docs.",
    ),
    "Django": (
        "Walk through models, views, templates, URL routing, and the built-in admin panel.",
        "Build a small Campus Event Registration web app with SQLite.",
    ),
    "Flask": (
        "Create routes returning HTML templates and JSON responses with clean blueprints.",
        "Build a simple URL Shortener or Feedback Form app stored in SQLite.",
    ),
    "Spring Boot": (
        "Create a REST controller, service layer, and repository with Spring Web & JPA.",
        "Build a Student Directory CRUD API backed by a local database.",
    ),
    "REST APIs": (
        "Learn HTTP verbs (GET/POST/PUT/DELETE), status codes (200/201/400/404), and JSON payloads.",
        "Build or consume a simple CRUD API and test every route in Postman.",
    ),
    "Authentication & JWT": (
        "Learn password hashing (never plain text!), login flows, and JWT expiry verification.",
        "Add a register/login protected route to a local Flask, FastAPI, or Express API.",
    ),
    "SQL": (
        "Practice SELECT, WHERE, GROUP BY, JOIN, and aggregate queries on sample CSV tables.",
        "Write 10 analytical queries on a fictional student-grades or sales SQLite database.",
    ),
    "PostgreSQL": (
        "Install locally or use SQLite/pgAdmin to practice primary keys, foreign keys, and indexes.",
        "Design a normalized 3-table schema (Users, Projects, Skills) with sample joins.",
    ),
    "MySQL": (
        "Practice creating tables, constraints, joins, and basic query optimization.",
        "Build a Library Management schema and write overdue-book report queries.",
    ),
    "MongoDB": (
        "Practice inserting, querying, updating, and indexing JSON-like documents.",
        "Store and filter sample project cards in a local MongoDB collection.",
    ),
    "Excel": (
        "Practice VLOOKUP/XLOOKUP, IF statements, conditional formatting, and Pivot Tables.",
        "Create a clean Monthly Budget & Expense dashboard workbook.",
    ),
    "Pandas": (
        "Load CSV files, handle missing values, group rows, merge tables, and filter data.",
        "Clean a messy sample dataset and export a summary table + insights.",
    ),
    "NumPy": (
        "Practice array slicing, broadcasting, vectorized math, and basic summary statistics.",
        "Write a small matrix-math and grade-normalizer notebook without Python loops.",
    ),
    "Data Cleaning": (
        "Practice fixing nulls, duplicate rows, inconsistent date formats, and text casing.",
        "Build a reusable Python data-cleaning script that logs every fix made.",
    ),
    "Data Visualization": (
        "Compare bar, line, scatter, and box plots; practice clear titles and axis labels.",
        "Create a 3-chart visual story summarizing a public sample dataset.",
    ),
    "Power BI": (
        "Import a CSV table, clean columns in Power Query, and add slicers and KPI cards.",
        "Build an interactive 1-page Student Placement or Sales Overview report.",
    ),
    "Tableau": (
        "Practice dimensions vs measures, calculated fields, filters, and dashboard actions.",
        "Design a clean interactive dashboard comparing sample job categories and skills.",
    ),
    "Statistics": (
        "Review mean, median, variance, distributions, correlation, and basic hypothesis testing.",
        "Summarize a sample dataset with distributions and interpret 3 real findings.",
    ),
    "Machine Learning": (
        "Learn train/test split, overfitting vs underfitting, classification, and regression basics.",
        "Train and compare two baseline models (e.g., Logistic Regression vs Decision Tree).",
    ),
    "Scikit-learn": (
        "Use Pipeline, StandardScaler, train_test_split, cross_val_score, and confusion_matrix.",
        "Build an end-to-end Titanic or Iris classifier with clean evaluation metrics.",
    ),
    "Feature Engineering": (
        "Practice one-hot encoding, scaling numeric columns, and handling missing indicators.",
        "Compare model accuracy before and after adding 2 engineered features.",
    ),
    "Model Evaluation": (
        "Practice accuracy, precision, recall, F1-score, MAE/RMSE, and reading confusion matrices.",
        "Write a short comparison table explaining which metric fits an imbalanced dataset.",
    ),
    "Natural Language Processing": (
        "Practice tokenization, stop-word removal, TF-IDF, and keyword vs semantic matching.",
        "Build a tiny Review Sentiment or FAQ Search tool in Python.",
    ),
    "Large Language Models": (
        "Learn tokens, context windows, temperature, grounding, and hallucination risks.",
        "Run a small local Ollama prompt test and log factual vs weak outputs.",
    ),
    "Prompt Engineering": (
        "Practice role instructions, few-shot examples, structured JSON output, and constraints.",
        "Create a prompt checklist comparing 3 prompt variations on the same task.",
    ),
    "RAG Basics": (
        "Learn chunking, embedding similarity retrieval, and passing retrieved context to a model.",
        "Prototype a mini Q&A script that answers strictly from 3 local Markdown notes.",
    ),
    "Streamlit": (
        "Practice layout columns, tabs, file_uploader, metrics, charts, and session_state.",
        "Turn a Python analysis script into a clean 1-page interactive web app.",
    ),
    "Git": (
        "Practice init, add, commit, status, diff, branch, merge, and writing clear commit messages.",
        "Track a small Python project with 2 feature branches merged cleanly into main.",
    ),
    "GitHub": (
        "Push a local repo, write a clear README with screenshots, and open a sample Pull Request.",
        "Publish one polished college project repository with setup instructions.",
    ),
    "Docker": (
        "Write a simple Dockerfile, build an image, run a container, and expose a local port.",
        "Containerize a small Flask or FastAPI hello-world app with a requirements.txt.",
    ),
    "CI/CD": (
        "Learn how automated linting and test pipelines run on every push/PR.",
        "Add a basic GitHub Actions workflow that runs pytest automatically.",
    ),
    "AWS Basics": (
        "Learn core free-tier concepts: IAM least privilege, S3 static hosting, and EC2 basics.",
        "Draw an architecture diagram for hosting a simple student web app securely.",
    ),
    "Linux": (
        "Practice ls, cd, grep, find, chmod, ps, pipes, and reading basic log files.",
        "Write a quick bash script that summarizes files and disk usage in a folder.",
    ),
    "Bash": (
        "Practice variables, loops, conditionals, exit codes, and piping command output.",
        "Create a safe backup-organizer script for sample text files.",
    ),
    "TCP/IP": (
        "Review IP addresses, subnets, DNS, ports (80/443/22), and the HTTP request lifecycle.",
        "Use ping/nslookup/tracert on your own network to map how a website loads.",
    ),
    "Network Security": (
        "Learn firewalls, least privilege, secure protocols (HTTPS/SSH), and common attack vectors.",
        "Write a 1-page security checklist for setting up a student home lab or web app.",
    ),
    "OWASP Top 10": (
        "Study SQL Injection, XSS, Broken Access Control, and insecure dependencies with fixes.",
        "Audit a sample Flask/Express form and document 3 simple defensive coding fixes.",
    ),
    "Vulnerability Assessment": (
        "Learn CVE severity scores (CVSS), patch prioritization, and safe authorized scanning.",
        "Practice checking outdated Python packages locally using pip check / review notes.",
    ),
    "SIEM Basics": (
        "Learn how logs are centralized, parsed, correlated, and turned into alerts.",
        "Write a Python script that flags repeated failed-login lines from a fake log file.",
    ),
    "Wireshark": (
        "Practice capturing HTTP/DNS packets on a local lab interface and using display filters.",
        "Document 3 normal DNS/TCP handshakes observed in a sample packet capture.",
    ),
    "Nmap": (
        "Learn port states (open/closed/filtered) on authorized localhost/lab targets only.",
        "Scan localhost in your own lab and explain what each open service is doing.",
    ),
    "Postman": (
        "Organize GET/POST collections, environment variables, and simple response assertions.",
        "Build a 5-request Postman test collection for a local demo API.",
    ),
    "API Testing": (
        "Check status codes, JSON schemas, missing fields, auth errors, and edge-case inputs.",
        "Write automated pytest checks verifying happy-path and error API responses.",
    ),
    "Manual Testing": (
        "Practice exploratory testing, positive/negative test cases, and clear bug reproduction steps.",
        "Write a structured test sheet covering 10 test scenarios for a login form.",
    ),
    "Test Case Design": (
        "Practice equivalence partitioning, boundary values, and preconditions/expected results.",
        "Design 12 test cases for a resume file uploader (valid, blank, large, wrong type).",
    ),
    "Bug Tracking": (
        "Practice writing reproducible bug reports with severity, steps, expected vs actual results.",
        "Log 5 sample UI/validation bugs neatly in a Markdown or Jira-style table.",
    ),
    "pytest": (
        "Practice test functions, assertions, fixtures, and @pytest.mark.parametrize.",
        "Write 6 unit tests for a small calculator or string-helper module.",
    ),
    "Kotlin": (
        "Practice null safety, data classes, lambdas, and collections in Kotlin.",
        "Write a small console Flashcard Quiz program in Kotlin.",
    ),
    "Android Studio": (
        "Learn activities/fragments, layout previews, Logcat debugging, and emulator runs.",
        "Build a simple 2-screen Note Viewer Android app with clean navigation.",
    ),
    "Figma": (
        "Practice frames, auto-layout, reusable components, typography, and color contrast.",
        "Wireframe a clean 3-screen mobile student study planner.",
    ),
}

# Category-level fallbacks so EVERY skill in data/skills.json gets helpful guidance
CATEGORY_LEARNING_FALLBACK: dict[str, tuple[str, str]] = {
    "programming_languages": (
        "Practice core syntax, data structures, loops, functions, and debugging small exercises.",
        "Build a tiny command-line utility project demonstrating clean code and input validation.",
    ),
    "web_frontend": (
        "Practice building reusable UI components, responsive spacing, and accessible states.",
        "Create a clean 1-page interactive showcase app and test it on desktop and mobile widths.",
    ),
    "web_backend_apis": (
        "Practice designing clean routes, request validation, error responses, and documentation.",
        "Build a small CRUD REST API with sample data and verify every endpoint.",
    ),
    "databases": (
        "Practice schema design, CRUD queries, indexing basics, and clean data relationships.",
        "Create a small multi-entity sample database and write 5 useful read/update queries.",
    ),
    "data_analytics_bi": (
        "Practice cleaning raw tables, computing summary metrics, and presenting visual trends.",
        "Publish a 1-page visual report answering 3 concrete questions on a sample dataset.",
    ),
    "ai_ml_nlp": (
        "Practice preprocessing inputs, building a simple baseline, and evaluating errors honestly.",
        "Create a small reproducible notebook or Streamlit demo explaining what worked and failed.",
    ),
    "cybersecurity": (
        "Practice safe fundamentals in a local lab, reading logs, and documenting defensive fixes.",
        "Write a concise security checklist and review one sample app against best practices.",
    ),
    "cloud_devops": (
        "Practice automating repetitive setup steps and understanding configuration safely.",
        "Containerize or script the setup of a small local project with clear README steps.",
    ),
    "mobile_development": (
        "Practice responsive mobile screens, user navigation, and safe JSON/API parsing.",
        "Build a compact 2-screen utility app and test it across two screen sizes.",
    ),
    "testing_qa": (
        "Practice writing repeatable positive, negative, and boundary test cases.",
        "Create a small automated or documented test suite covering a demo feature end to end.",
    ),
    "tools_and_vcs": (
        "Practice integrating this tool into your daily workflow on a small college project.",
        "Apply the workflow cleanly inside one portfolio repository with clear documentation.",
    ),
    "ui_ux_design": (
        "Practice user flows, visual hierarchy, contrast accessibility, and quick feedback loops.",
        "Design a clickable 3-screen prototype and gather feedback from 2 peers.",
    ),
}


@dataclass
class SkillGapItem:
    """One missing skill prioritized across the Top 5 recommended jobs."""

    skill: str
    category_label: str
    priority: str  # "High", "Medium", or "Low"
    required_in_jobs: list[str] = field(default_factory=list)
    preferred_in_jobs: list[str] = field(default_factory=list)
    relevant_jobs: list[str] = field(default_factory=list)
    job_count: int = 0
    reason: str = ""
    practical_exercise: str = ""
    project_idea: str = ""


@dataclass
class RoadmapStage:
    """One ordered stage of the personalized beginner-friendly roadmap."""

    stage_name: str
    goal: str
    estimated_focus: str
    skills: list[SkillGapItem] = field(default_factory=list)


@dataclass
class SkillGapReport:
    """Complete Phase 7 Skill Gap Analysis & Learning Roadmap result."""

    has_resume_text: bool
    has_recommendations: bool
    analyzed_job_titles: list[str] = field(default_factory=list)
    existing_skills: list[str] = field(default_factory=list)
    all_candidate_tech_skills: list[str] = field(default_factory=list)
    missing_required_skills: list[str] = field(default_factory=list)
    missing_preferred_skills: list[str] = field(default_factory=list)
    shared_skills: list[dict] = field(default_factory=list)
    gap_items: list[SkillGapItem] = field(default_factory=list)
    high_priority: list[SkillGapItem] = field(default_factory=list)
    medium_priority: list[SkillGapItem] = field(default_factory=list)
    low_priority: list[SkillGapItem] = field(default_factory=list)
    roadmap_stages: list[RoadmapStage] = field(default_factory=list)
    guidance_message: str = ""
    disclaimer: str = SKILL_GAP_DISCLAIMER


def _build_skill_category_lookup(skills_data: dict) -> dict[str, str]:
    """Map canonical technical skill name -> raw category key from skills.json."""
    lookup: dict[str, str] = {}
    for cat_key, items in skills_data.get("technical_skills", {}).items():
        for skill in items:
            lookup[skill] = cat_key
    return lookup


def _get_exercise_and_project(skill: str, category_key: str) -> tuple[str, str]:
    """Return a practical exercise and mini-project idea for any skill."""
    if skill in SKILL_LEARNING_GUIDE:
        return SKILL_LEARNING_GUIDE[skill]
    if category_key in CATEGORY_LEARNING_FALLBACK:
        return CATEGORY_LEARNING_FALLBACK[category_key]
    return (
        f"Study the official beginner documentation for {skill} and try 3 small examples.",
        f"Add a focused mini-feature using {skill} to one of your college projects.",
    )


def analyze_skill_gaps(
    analysis: ResumeAnalysisResult,
    match_summary: JobMatchingSummary,
    recommendation_report: RecommendationReport,
    skills_data: dict | None = None,
) -> SkillGapReport:
    """Analyze skill gaps against the candidate's Top 5 recommended jobs.

    Priority Rules (transparent & deterministic):
      - High Priority   : Required by 2 or more top recommended jobs
      - Medium Priority : Required by 1 top recommended job
      - Low Priority    : Listed as preferred/bonus only across top recommended jobs
    """
    if not match_summary.has_resume_text or not recommendation_report.has_resume_text:
        return SkillGapReport(
            has_resume_text=False,
            has_recommendations=False,
            guidance_message="Upload a readable PDF or DOCX resume to analyze skill gaps and generate a learning roadmap.",
            disclaimer=SKILL_GAP_DISCLAIMER,
        )

    if not recommendation_report.has_suitable_matches or not recommendation_report.top_recommendations:
        return SkillGapReport(
            has_resume_text=True,
            has_recommendations=False,
            all_candidate_tech_skills=list(analysis.skills.technical_skills),
            guidance_message=(
                "No recommended jobs met the minimum threshold yet, so we recommend starting "
                "with core programming fundamentals (e.g., Python or HTML/CSS/JavaScript, SQL, and Git) "
                "and adding your genuine coursework projects to your resume."
            ),
            disclaimer=SKILL_GAP_DISCLAIMER,
        )

    taxonomy = skills_data if skills_data is not None else load_skills_data()
    skill_to_cat = _build_skill_category_lookup(taxonomy)
    candidate_tech = set(analysis.skills.technical_skills)

    # Look up full JobMatchResult objects for the Top 5 recommended jobs
    match_by_id: dict[str, JobMatchResult] = {m.job_id: m for m in match_summary.matches}
    top_jobs: list[JobMatchResult] = [
        match_by_id[rec.job_id]
        for rec in recommendation_report.top_recommendations
        if rec.job_id in match_by_id
    ]
    analyzed_titles = [j.title for j in top_jobs]

    # Track where every required/preferred skill appears across the top recommended jobs
    req_map: dict[str, list[str]] = defaultdict(list)
    pref_map: dict[str, list[str]] = defaultdict(list)
    all_job_skills: dict[str, set[str]] = defaultdict(set)
    matched_existing_set: set[str] = set()

    for job in top_jobs:
        title = job.title
        for skill in job.matching_required_skills:
            matched_existing_set.add(skill)
            all_job_skills[skill].add(title)
        for skill in job.matching_preferred_skills:
            matched_existing_set.add(skill)
            all_job_skills[skill].add(title)
        for skill in job.missing_required_skills:
            req_map[skill].append(title)
            all_job_skills[skill].add(title)
        for skill in job.missing_preferred_skills:
            pref_map[skill].append(title)
            all_job_skills[skill].add(title)

    # Shared skills across 2+ recommended jobs (shows the core common toolkit!)
    shared_skills: list[dict] = []
    for skill, titles_set in all_job_skills.items():
        if len(titles_set) >= 2:
            shared_skills.append(
                {
                    "skill": skill,
                    "job_count": len(titles_set),
                    "status": "Already Have" if skill in candidate_tech else "Missing",
                    "relevant_jobs": sorted(titles_set),
                }
            )
    shared_skills.sort(key=lambda item: (-item["job_count"], item["status"] != "Missing", item["skill"]))

    # Build prioritized SkillGapItem list for every missing skill
    all_missing_skills = sorted(set(req_map.keys()) | set(pref_map.keys()))
    gap_items: list[SkillGapItem] = []

    for skill in all_missing_skills:
        req_jobs = sorted(set(req_map.get(skill, [])))
        pref_jobs = sorted(set(pref_map.get(skill, [])))
        rel_jobs = sorted(set(req_jobs) | set(pref_jobs))
        cat_key = skill_to_cat.get(skill, "tools_and_vcs")
        cat_label = format_category_label(cat_key)

        if len(req_jobs) >= 2:
            priority = "High"
            reason = (
                f"Required by {len(req_jobs)} of your top {len(top_jobs)} recommended roles — "
                "learning this gives the widest immediate boost."
            )
        elif len(req_jobs) == 1:
            priority = "Medium"
            reason = f"Required by {req_jobs[0]}" + (
                f" and preferred in {len(pref_jobs)} other role(s)." if pref_jobs else "."
            )
        else:
            priority = "Low"
            reason = (
                f"Listed as a preferred (bonus) skill in {len(pref_jobs)} recommended role(s) "
                "— helpful after covering required fundamentals."
            )

        exercise, project = _get_exercise_and_project(skill, cat_key)
        gap_items.append(
            SkillGapItem(
                skill=skill,
                category_label=cat_label,
                priority=priority,
                required_in_jobs=req_jobs,
                preferred_in_jobs=pref_jobs,
                relevant_jobs=rel_jobs,
                job_count=len(rel_jobs),
                reason=reason,
                practical_exercise=exercise,
                project_idea=project,
            )
        )

    priority_rank = {"High": 0, "Medium": 1, "Low": 2}
    gap_items.sort(
        key=lambda item: (
            priority_rank[item.priority],
            -len(item.required_in_jobs),
            -item.job_count,
            item.skill,
        )
    )

    high_priority = [item for item in gap_items if item.priority == "High"]
    medium_priority = [item for item in gap_items if item.priority == "Medium"]
    low_priority = [item for item in gap_items if item.priority == "Low"]

    # Build ordered 3-stage personalized learning roadmap
    roadmap_stages: list[RoadmapStage] = []
    if high_priority:
        roadmap_stages.append(
            RoadmapStage(
                stage_name="Step 1: Learn First (High Priority)",
                goal="Close core gaps required across multiple recommended jobs.",
                estimated_focus="Pick 1–2 skills at a time and complete one small exercise each.",
                skills=high_priority,
            )
        )
    if medium_priority:
        roadmap_stages.append(
            RoadmapStage(
                stage_name="Step 2: Learn Next (Medium Priority)",
                goal="Round out role-specific requirements for your target job titles.",
                estimated_focus="Combine each skill into a small portfolio project or GitHub repo.",
                skills=medium_priority,
            )
        )
    if low_priority:
        roadmap_stages.append(
            RoadmapStage(
                stage_name="Step 3: Bonus Skills (Low Priority)",
                goal="Stand out with preferred nice-to-have skills after mastering the basics.",
                estimated_focus="Optional depth once your required skills feel comfortable.",
                skills=low_priority,
            )
        )

    existing_sorted = sorted(matched_existing_set)
    missing_req_sorted = sorted(req_map.keys())
    missing_pref_only_sorted = sorted(set(pref_map.keys()) - set(req_map.keys()))

    if not gap_items:
        guidance_message = (
            "You already have every listed required and preferred technical skill across your "
            f"top {len(top_jobs)} recommended roles! Focus on polishing project depth and clear documentation."
        )
    elif len(analysis.skills.technical_skills) <= 3:
        guidance_message = (
            f"Starting from {len(analysis.skills.technical_skills)} recognized technical skill(s), "
            f"we mapped {len(gap_items)} skill(s) across your top {len(top_jobs)} roles. "
            "Focus calmly on Step 1 first — small consistent practice beats trying to learn everything at once!"
        )
    else:
        guidance_message = (
            f"Compared your skills against your top {len(top_jobs)} recommended jobs: "
            f"{len(high_priority)} High, {len(medium_priority)} Medium, and {len(low_priority)} Low priority gap(s) found."
        )

    return SkillGapReport(
        has_resume_text=True,
        has_recommendations=True,
        analyzed_job_titles=analyzed_titles,
        existing_skills=existing_sorted,
        all_candidate_tech_skills=sorted(candidate_tech),
        missing_required_skills=missing_req_sorted,
        missing_preferred_skills=missing_pref_only_sorted,
        shared_skills=shared_skills,
        gap_items=gap_items,
        high_priority=high_priority,
        medium_priority=medium_priority,
        low_priority=low_priority,
        roadmap_stages=roadmap_stages,
        guidance_message=guidance_message,
        disclaimer=SKILL_GAP_DISCLAIMER,
    )
