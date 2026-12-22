# ==============================================================================
# NextStep AI — Dataset Validation Script (tests/validate_datasets.py)
# ==============================================================================
# Phase 3: Validates jobs.json, skills.json, and test_cases.json for:
#   - Valid JSON syntax (UTF-8)
#   - Required fields and non-empty values
#   - Minimum 25 jobs and unique job IDs
#   - Inclusion of key entry-level roles
#   - Consistency between jobs.json, skills.json, and test_cases.json
#   - Privacy check (no email addresses or phone numbers in synthetic profiles)
#
# Run from the project root:
#     python tests/validate_datasets.py
# ==============================================================================

from __future__ import annotations

import json
from pathlib import Path
import re
import sys


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"

REQUIRED_JOB_FIELDS = {
    "job_id": str,
    "title": str,
    "category": str,
    "description": str,
    "required_skills": list,
    "preferred_skills": list,
    "soft_skills": list,
    "education": str,
    "experience_level": str,
    "responsibilities": list,
}

REQUIRED_JOB_CATEGORIES = {
    "Python Developer",
    "Java Developer",
    "Web Developer",
    "Frontend Developer",
    "Backend Developer",
    "Full Stack Developer",
    "Data Analyst",
    "Machine Learning Intern",
    "AI Intern",
    "Cybersecurity Analyst",
}

REQUIRED_TEST_CASE_FIELDS = {
    "case_id": str,
    "label": str,
    "summary": str,
    "education": str,
    "experience_level": str,
    "technical_skills": list,
    "soft_skills": list,
    "expected_top_job_ids": list,
    "expected_top_categories": list,
    "expected_missing_skills_note": str,
}

EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_PATTERN = re.compile(r"\b\d{10}\b")


def load_json(path: Path) -> object:
    """Load and parse a UTF-8 JSON file, raising a clear error if invalid."""
    if not path.exists():
        raise FileNotFoundError(f"Missing dataset file: {path}")
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def validate_skills(skills_data: object) -> tuple[set[str], set[str], list[str]]:
    """Validate data/skills.json and return (tech_skills, soft_skills, errors)."""
    errors: list[str] = []
    tech_skills: set[str] = set()
    soft_skills: set[str] = set()

    if not isinstance(skills_data, dict):
        return tech_skills, soft_skills, ["skills.json must be a JSON object."]

    for key in ("technical_skills", "soft_skills", "role_specific_skills"):
        if key not in skills_data:
            errors.append(f"skills.json missing top-level key: '{key}'")

    # Technical skills (grouped by category)
    tech_groups = skills_data.get("technical_skills", {})
    if not isinstance(tech_groups, dict) or not tech_groups:
        errors.append("skills.json 'technical_skills' must be a non-empty object.")
    else:
        for group_name, items in tech_groups.items():
            if not isinstance(items, list) or not items:
                errors.append(f"skills.json technical group '{group_name}' must be a non-empty list.")
                continue
            for item in items:
                if not isinstance(item, str) or not item.strip():
                    errors.append(f"Invalid skill value in technical_skills.{group_name}: {item!r}")
                elif item in tech_skills:
                    errors.append(f"Duplicate technical skill in skills.json: '{item}'")
                else:
                    tech_skills.add(item)

    # Soft skills
    soft_list = skills_data.get("soft_skills", [])
    if not isinstance(soft_list, list) or not soft_list:
        errors.append("skills.json 'soft_skills' must be a non-empty list.")
    else:
        for item in soft_list:
            if not isinstance(item, str) or not item.strip():
                errors.append(f"Invalid soft skill value: {item!r}")
            elif item in soft_skills:
                errors.append(f"Duplicate soft skill in skills.json: '{item}'")
            else:
                soft_skills.add(item)

    all_canonical = tech_skills | soft_skills

    # Role-specific skill mappings must reference canonical skills
    role_map = skills_data.get("role_specific_skills", {})
    if not isinstance(role_map, dict) or not role_map:
        errors.append("skills.json 'role_specific_skills' must be a non-empty object.")
    else:
        for role_name, items in role_map.items():
            if not isinstance(items, list) or not items:
                errors.append(f"role_specific_skills['{role_name}'] must be a non-empty list.")
                continue
            for skill in items:
                if skill not in all_canonical:
                    errors.append(
                        f"role_specific_skills['{role_name}'] references unknown skill '{skill}'."
                    )

    # Optional skill aliases must map to canonical skills
    aliases = skills_data.get("skill_aliases", {})
    if isinstance(aliases, dict):
        for alias, target in aliases.items():
            if target not in all_canonical:
                errors.append(f"skill_aliases['{alias}'] points to unknown skill '{target}'.")

    return tech_skills, soft_skills, errors


def validate_jobs(
    jobs_data: object, tech_skills: set[str], soft_skills: set[str]
) -> tuple[set[str], set[str], list[str]]:
    """Validate data/jobs.json and return (job_ids, categories, errors)."""
    errors: list[str] = []
    job_ids: set[str] = set()
    categories: set[str] = set()

    if not isinstance(jobs_data, list):
        return job_ids, categories, ["jobs.json must be a JSON array of job profiles."]

    if len(jobs_data) < 25:
        errors.append(f"jobs.json must contain at least 25 jobs (found {len(jobs_data)}).")

    for index, job in enumerate(jobs_data, start=1):
        label = job.get("job_id", f"index {index}") if isinstance(job, dict) else f"index {index}"
        if not isinstance(job, dict):
            errors.append(f"Job at index {index} must be a JSON object.")
            continue

        # Required fields and type checks
        for field, expected_type in REQUIRED_JOB_FIELDS.items():
            if field not in job:
                errors.append(f"Job '{label}' missing required field '{field}'.")
                continue
            value = job[field]
            if not isinstance(value, expected_type):
                errors.append(
                    f"Job '{label}' field '{field}' expected {expected_type.__name__}, "
                    f"got {type(value).__name__}."
                )
            elif expected_type is str and not value.strip():
                errors.append(f"Job '{label}' field '{field}' must not be empty.")
            elif expected_type is list and not value:
                errors.append(f"Job '{label}' field '{field}' must be a non-empty list.")

        # Unique job ID check
        job_id = job.get("job_id")
        if isinstance(job_id, str):
            if job_id in job_ids:
                errors.append(f"Duplicate job_id found: '{job_id}'.")
            job_ids.add(job_id)

        category = job.get("category")
        if isinstance(category, str):
            categories.add(category)

        # Duplicate skills inside a single job & canonical lookup against skills.json
        for skill_field, allowed_set in (
            ("required_skills", tech_skills),
            ("preferred_skills", tech_skills),
            ("soft_skills", soft_skills),
        ):
            skills_list = job.get(skill_field, [])
            if not isinstance(skills_list, list):
                continue
            if len(skills_list) != len(set(skills_list)):
                errors.append(f"Job '{label}' has duplicate entries in '{skill_field}'.")
            for skill in skills_list:
                if skill not in allowed_set:
                    errors.append(
                        f"Job '{label}' field '{skill_field}' contains unknown skill '{skill}' "
                        "(not listed in skills.json)."
                    )

        # Check no skill is listed as both required and preferred
        overlap = set(job.get("required_skills", [])) & set(job.get("preferred_skills", []))
        if overlap:
            errors.append(
                f"Job '{label}' lists the same skill(s) in both required and preferred: {sorted(overlap)}"
            )

    missing_categories = REQUIRED_JOB_CATEGORIES - categories
    if missing_categories:
        errors.append(f"jobs.json missing required role categories: {sorted(missing_categories)}")

    return job_ids, categories, errors


def validate_test_cases(
    cases_data: object,
    job_ids: set[str],
    categories: set[str],
    tech_skills: set[str],
    soft_skills: set[str],
) -> list[str]:
    """Validate data/test_cases.json including cross-references and privacy."""
    errors: list[str] = []

    if not isinstance(cases_data, list) or not cases_data:
        return ["test_cases.json must be a non-empty JSON array."]

    seen_ids: set[str] = set()
    for index, case in enumerate(cases_data, start=1):
        label = case.get("case_id", f"index {index}") if isinstance(case, dict) else f"index {index}"
        if not isinstance(case, dict):
            errors.append(f"Test case at index {index} must be a JSON object.")
            continue

        for field, expected_type in REQUIRED_TEST_CASE_FIELDS.items():
            if field not in case:
                errors.append(f"Test case '{label}' missing required field '{field}'.")
            elif not isinstance(case[field], expected_type):
                errors.append(f"Test case '{label}' field '{field}' has wrong type.")
            elif expected_type is str and not case[field].strip():
                errors.append(f"Test case '{label}' field '{field}' must not be empty.")
            elif expected_type is list and not case[field]:
                errors.append(f"Test case '{label}' field '{field}' must be non-empty.")

        case_id = case.get("case_id")
        if isinstance(case_id, str):
            if case_id in seen_ids:
                errors.append(f"Duplicate case_id found: '{case_id}'.")
            seen_ids.add(case_id)

        # Cross-check job IDs and categories
        for jid in case.get("expected_top_job_ids", []):
            if jid not in job_ids:
                errors.append(f"Test case '{label}' references unknown job_id '{jid}'.")
        for cat in case.get("expected_top_categories", []):
            if cat not in categories:
                errors.append(f"Test case '{label}' references unknown category '{cat}'.")

        # Cross-check skills against skills.json
        for skill in case.get("technical_skills", []):
            if skill not in tech_skills:
                errors.append(f"Test case '{label}' has unknown technical skill '{skill}'.")
        for skill in case.get("soft_skills", []):
            if skill not in soft_skills:
                errors.append(f"Test case '{label}' has unknown soft skill '{skill}'.")

        # Privacy check: ensure no accidental emails or 10-digit phone numbers
        raw_text = json.dumps(case)
        if EMAIL_PATTERN.search(raw_text):
            errors.append(f"Privacy check failed: email address detected in test case '{label}'.")
        if PHONE_PATTERN.search(raw_text):
            errors.append(f"Privacy check failed: phone number detected in test case '{label}'.")

    return errors


def main() -> int:
    print("=" * 64)
    print("NextStep AI — Phase 3 Dataset Validation")
    print("=" * 64)

    all_errors: list[str] = []

    try:
        skills_data = load_json(DATA_DIR / "skills.json")
        jobs_data = load_json(DATA_DIR / "jobs.json")
        cases_data = load_json(DATA_DIR / "test_cases.json")
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"[FAIL] Could not load JSON dataset: {exc}")
        return 1

    tech_skills, soft_skills, skill_errors = validate_skills(skills_data)
    job_ids, categories, job_errors = validate_jobs(jobs_data, tech_skills, soft_skills)
    case_errors = validate_test_cases(cases_data, job_ids, categories, tech_skills, soft_skills)

    all_errors.extend(skill_errors + job_errors + case_errors)

    print(f"skills.json     : {len(tech_skills)} technical skills, {len(soft_skills)} soft skills, "
          f"{len(skills_data.get('role_specific_skills', {}))} role maps, "
          f"{len(skills_data.get('skill_aliases', {}))} aliases")
    print(f"jobs.json       : {len(job_ids)} unique jobs across {len(categories)} categories")
    print(f"test_cases.json : {len(cases_data)} synthetic candidate profiles")
    print("-" * 64)

    if all_errors:
        print(f"[FAIL] Found {len(all_errors)} validation issue(s):")
        for err in all_errors:
            print(f"  - {err}")
        return 1

    print("[PASS] All 3 datasets passed syntax, schema, consistency, and privacy checks!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
