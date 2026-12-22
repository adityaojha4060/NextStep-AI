# NextStep AI

**Your Skills. Your Future. Your Next Step.**

A privacy-first, locally runnable AI Resume Analyzer & Job Recommendation System built for **college students, fresh graduates, and entry-level job seekers** as part of the **IBM Bharat Cares Internship**.

---

## Project Overview & Objectives

NextStep AI helps students and freshers understand their resumes clearly, compare their current skills against sample entry-level job roles, spot missing skills, follow a beginner-friendly learning roadmap, and ask grounded career questions using a **local** large language model (**Ollama / `llama3:latest`**).

**Core Objectives:**
- Parse PDF and DOCX resumes **locally in memory** without uploading personal data to external servers.
- Extract real technical and soft skills (including common abbreviations like `JS`, `ML`, and `NLP`) without fabricating qualifications.
- Calculate a **transparent, explainable** resume quality score (not an official employer ATS score).
- Match resumes against a structured local dataset of **26 sample entry-level job roles** and rank suitable opportunities.
- Prioritize missing skills into an actionable learning roadmap with a local session progress tracker.
- Provide grounded career Q&A strictly through **local Ollama (`localhost` / `127.0.0.1`)**.
- Export a clean, privacy-scrubbed **PDF career report** generated strictly in memory.

**Target Audience:** College students, fresh graduates, and entry-level job seekers.

---

## Application Sections (All 8 Dashboard Pages)

1. **Overview Dashboard** *(main landing page after upload)* — KPI summary strip, recommended career direction, interactive Plotly resume score gauge, technical vs. soft skills donut chart, top 10 job match comparison chart, skill gap overview chart, and one-click PDF report download.
2. **Upload & Text** — Upload or replace PDF/DOCX resumes (max 10 MB), inspect file metadata (type, size, pages or paragraphs/tables, word/character counts), view readable extracted text or copy-friendly raw text, and gracefully handle blank, corrupted, encrypted, oversized, unsupported, and scanned (image-only) PDFs.
3. **Resume Analysis** — Transparent 100-point Resume Quality Score (explicitly **not** an official ATS score), earned-vs-max score breakdown chart, technical skills grouped by category, soft skills, recognized aliases, detected core sections (`Education`, `Projects`, `Experience`), completeness checklist, strengths, missing information, and actionable suggestions.
4. **Job Matching** — Compares the resume against all 26 roles in `data/jobs.json` using required technical skills (55%), preferred skills (20%), soft skills (10%), and TF-IDF cosine text relevance (15%), with category and minimum match filters, top-10 comparison chart, ranked table, and detailed per-job breakdowns.
5. **Job Recommendations** — Deterministic **Top 5 Recommended Jobs**, inferred **Career Direction**, and three duplicate-free groups: **Best Matches** (65%+), **Jobs Worth Exploring** (35%–64.9%), and **Beginner-Friendly Opportunities** (remaining Internship/Fresher roles ≥ 10%).
6. **Skill Gap & Roadmap** — Compares current skills against the Top 5 recommended jobs, highlights shared skills across 2+ roles, prioritizes gaps (**High**: required by 2+ jobs, **Medium**: required by 1 job, **Low**: preferred only), provides beginner-friendly practice exercises and mini-project ideas, and includes a session-only progress tracker with JSON export.
7. **AI Career Assistant (Ollama)** — Local Q&A powered strictly by `llama3:latest` on `http://localhost:11434` / `http://127.0.0.1`. Uses grounded Phase 4–7 analysis summaries with raw contact details excluded, starter question buttons, rolling session history (capped at 6 messages), and clear offline/timeout/error handling.
8. **PDF Report** — Summary preview and one-click download of a formatted A4 ReportLab PDF generated strictly in memory (never auto-saved to disk), excluding raw emails, phone numbers, and personal links.

---

## Technology Stack & Architecture

NextStep AI intentionally uses a **lightweight, free, fully local Python stack** with zero paid APIs and zero cloud AI services:

| Layer | Technology | Purpose |
| :--- | :--- | :--- |
| **Language** | Python 3.11 | Modular application logic |
| **Web Dashboard** | Streamlit | Multi-page blue-and-white interface & session state |
| **PDF Parsing** | PyMuPDF (`pymupdf`) | In-memory PDF text extraction & scanned PDF detection |
| **DOCX Parsing** | python-docx | In-memory Word paragraph & table extraction |
| **Skill Extraction** | Custom taxonomy + regex (`data/skills.json`) | Canonical skill & alias matching with false-positive guards |
| **Job Matching** | Pure-Python TF-IDF + cosine similarity + skill scoring | Transparent, deterministic local matching (no heavy ML downloads) |
| **Local GenAI** | Ollama (`ollama` client + `llama3:latest`) | Grounded local-only career Q&A |
| **Charts** | Plotly | Interactive dashboard visualizations |
| **PDF Reports** | ReportLab | In-memory downloadable PDF career report |
| **Testing** | pytest | Automated unit, integration, navigation, and privacy tests |

```text
PDF / DOCX Upload (in memory)
        │
        ▼
modules/resume_parser.py      (PyMuPDF / python-docx)
        │
        ▼
modules/skill_extractor.py    (data/skills.json + aliases)
        │
        ▼
modules/resume_analyzer.py    (sections + transparent 100-pt score)
        │
        ▼
modules/job_matcher.py        (data/jobs.json + weighted TF-IDF match)
        │
        ▼
modules/recommendation.py     (Top 5 + Career Direction + 3 unique groups)
        │
        ▼
modules/skill_gap.py          (High / Medium / Low priorities + roadmap)
        │
        ├──▶ utils/charts.py         (Plotly interactive charts)
        ├──▶ utils/pdf_report.py     (ReportLab in-memory PDF export)
        └──▶ modules/ai_assistant.py (Local Ollama localhost:11434 only)
```

---

## Folder Structure

```text
NextStep_AI/
├── app.py                     # Main multi-page Streamlit dashboard
├── requirements.txt           # Lightweight Python dependencies
├── README.md                  # Project documentation
├── .gitignore                 # Excludes .venv, caches, secrets, private files
├── .streamlit/
│   └── config.toml            # Blue-and-white Streamlit theme configuration
├── assets/
│   └── styles.css             # Custom career-tech stylesheet
├── data/
│   ├── jobs.json              # 26 sample entry-level job profiles (16 categories)
│   ├── skills.json            # 139 tech skills, 14 soft skills, 16 role maps, 33 aliases
│   └── test_cases.json        # 12 fictional candidate profiles (no personal data)
├── modules/
│   ├── __init__.py
│   ├── resume_parser.py       # PDF & DOCX in-memory extraction
│   ├── skill_extractor.py     # Canonical skill & alias detection
│   ├── resume_analyzer.py     # Section detection & transparent quality scoring
│   ├── job_matcher.py         # Weighted skill + TF-IDF cosine matching
│   ├── recommendation.py      # Top 5, career direction & duplicate-free groups
│   ├── skill_gap.py           # Prioritized skill gaps & learning roadmap
│   └── ai_assistant.py        # Local-only Ollama career assistant
├── utils/
│   ├── __init__.py
│   ├── charts.py              # 6 interactive Plotly chart builders
│   └── pdf_report.py          # In-memory ReportLab PDF generator
├── tests/
│   ├── sample_files/          # blank_resume.pdf, scanned_resume.pdf, unsupported_resume.txt
│   ├── validate_datasets.py   # JSON schema, consistency, and privacy validator
│   ├── test_resume_parser.py
│   ├── test_resume_analyzer.py
│   ├── test_job_matcher.py
│   ├── test_recommendation.py
│   ├── test_skill_gap.py
│   ├── test_ai_assistant.py
│   ├── test_dashboard_and_pdf.py
│   └── test_navigation_state.py
├── reports/                   # Local output folder (PDFs ignored by Git)
└── docs/                      # Internship documentation & final project report
```

---

## Installation & Setup (Windows PowerShell)

```powershell
# 1. Create a virtual environment using Python 3.11
py -3.11 -m venv .venv

# 2. Activate the virtual environment
.\.venv\Scripts\Activate.ps1

#    (If Windows blocks activation scripts in this terminal, run once:)
#    Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass

# 3. Upgrade pip and install the required lightweight packages
python -m pip install --upgrade pip
pip install -r requirements.txt
```

---

## How to Run the Application

1. **Start the Streamlit dashboard:**
   ```powershell
   .\.venv\Scripts\Activate.ps1
   streamlit run app.py
   ```
   Open the local URL shown in the terminal (default: `http://localhost:8501`).

2. **Use the Local AI Career Assistant (optional — Section 7 page):**
   Ensure [Ollama](https://ollama.com/) is installed and running locally with `llama3:latest`:
   ```powershell
   # Start the local Ollama server (skip if the Ollama desktop app is already running)
   ollama serve

   # Check installed local models
   ollama list

   # Only if llama3:latest is not yet downloaded on your computer:
   ollama pull llama3:latest
   ```
   The rest of NextStep AI (upload, analysis, matching, recommendations, roadmap, charts, and PDF export) works even when Ollama is stopped.

---

## How to Run Tests & Dataset Validation

```powershell
# Run the complete automated pytest suite
pytest -v

# Validate data/jobs.json, data/skills.json, and data/test_cases.json
python tests/validate_datasets.py
```

**Verified Test Results (Current Project State):**
- **Automated Test Suite (`pytest`):** **`127 passed`** across 8 test modules (0 failures):
  - `test_resume_parser.py` — 13 passed
  - `test_resume_analyzer.py` — 19 passed
  - `test_job_matcher.py` — 17 passed
  - `test_recommendation.py` — 17 passed
  - `test_skill_gap.py` — 15 passed
  - `test_ai_assistant.py` — 33 passed (including local-only host enforcement and email scrubbing)
  - `test_dashboard_and_pdf.py` — 8 passed
  - `test_navigation_state.py` — 5 passed (including all 8 dashboard pages & upload redirect regression checks)
- **Dataset Validation (`tests/validate_datasets.py`):** **`[PASS]`**
  - `139` technical skills, `14` soft skills, `16` role maps, `33` aliases
  - `26` unique entry-level jobs across `16` categories
  - `12` synthetic candidate profiles with zero real personal contact details

---

## Privacy & Security

- **100% local in-memory processing:** Uploaded PDF/DOCX resumes are read from memory (`bytes` / `BytesIO`) and never written to disk or uploaded to cloud services.
- **Strict local-only Ollama enforcement:** `modules/ai_assistant.py` allows **only** `http://localhost` and `http://127.0.0.1` hosts and blocks external URLs, LAN/public IPs, embedded credentials, and non-`http` schemes.
- **Contact-detail redaction:** Raw email addresses, phone numbers, and personal URLs are scrubbed from both the Ollama prompt context and the exported PDF report.
- **No hardcoded secrets:** Zero API keys, passwords, or cloud tokens exist in the codebase.
- **Git privacy rules:** `.gitignore` excludes `.venv/`, caches, `.env`, `uploads/`, `reports/*.pdf`, and `.streamlit/secrets.toml`.
- **Synthetic test data only:** All profiles in `data/test_cases.json` and sample test files are fictional.

---

## Known Limitations

- **Sample job dataset only:** Job matching and recommendations use 26 curated sample entry-level roles in `data/jobs.json` — **not** live job listings.
- **Lexical + TF-IDF matching:** Matching combines canonical skill-set overlap with pure-Python TF-IDF cosine similarity (chosen to stay lightweight without installing PyTorch/Sentence Transformers).
- **No OCR for scanned PDFs:** Image-only/scanned PDFs are detected and flagged with a friendly warning, but text is not extracted via OCR.
- **Session-only persistence:** Active resume data, learned-skill checkboxes, and AI chat history (capped at 6 messages) live in browser session memory only and clear on full refresh (intentional for privacy; no database required).
- **PDF report format:** Generated reports use clean ReportLab tables rather than embedded Plotly chart snapshots to avoid extra headless rendering dependencies.
- **Local LLM speed:** `llama3:latest` response time depends on local CPU/RAM (default request timeout is 60 seconds).
- **Responsible AI disclaimer:** Resume quality scores and job match percentages are transparent educational estimates — **not** official employer ATS scores, and **not** guarantees of interviews or employment.

---

## Development Roadmap

- [x] **Phase 1:** Environment inspection and project setup
- [x] **Phase 2:** Resume upload and text extraction
- [x] **Phase 3:** Sample job dataset creation
- [x] **Phase 4:** Resume analysis engine
- [x] **Phase 5:** Local job matching engine (TF-IDF + canonical skill match)
- [x] **Phase 6:** Personalized job recommendation system
- [x] **Phase 7:** Skill gap analysis & learning roadmap
- [x] **Phase 8:** Local Ollama AI career assistant
- [x] **Phase 9:** Professional Streamlit dashboard & PDF reports
- [ ] **Phase 10:** Final audit, documentation, project report PDF & GitHub submission *(in progress)*

---

## Internship Context

Developed for the **IBM Bharat Cares Internship** as a practical, beginner-friendly, privacy-first Generative AI / NLP career assistance application.
