"""Helpers for the job matching tests: sample profiles, jobs and job analyses."""

from datetime import datetime, timedelta, timezone

from cv_profile.schemas import CandidateProfile
from job_analysis.schemas import JobAnalysis

NOW = datetime(2026, 11, 2, 12, 0, tzinfo=timezone.utc)


def make_profile(**changes) -> CandidateProfile:
    values = {
        "skills": [{"name": "Python", "evidence": None}, {"name": "Docker", "evidence": None}],
        "languages": [{"language": "English", "level": "C1", "evidence": None}],
        "years_of_experience": 2,
        "seniority": "junior",
        "preferred_locations": [],
        "remote_only": False,
    }
    values.update(changes)
    return CandidateProfile.model_validate(values)


def make_job(dedupe_key="job", **changes) -> dict:
    job = {
        "dedupe_key": dedupe_key,
        "title": "Junior Python Developer",
        "company": "Example Company",
        "location": "Berlin, Germany",
        "remote_guess": False,
        "description": "Python and Docker.",
        "published_at": (NOW - timedelta(hours=1)).isoformat(),
    }
    job.update(changes)
    return job


def make_analysis(**changes) -> JobAnalysis:
    values = {
        "required_skills": [],
        "preferred_skills": [],
        "skill_groups": [],
        "languages": [],
        "experience": None,
        "remote": {"mode": "unspecified", "locations": [], "evidence": None},
        "seniority": {"level": "unspecified", "evidence": None},
    }
    values.update(changes)
    return JobAnalysis.model_validate(values)


def skill(name: str) -> dict:
    return {"name": name, "evidence": f"{name} is mentioned."}


def language(name: str, requirement: str, level: str | None = None) -> dict:
    return {"language": name, "requirement": requirement, "level": level,
            "evidence": f"{name} {level or ''}".strip()}

