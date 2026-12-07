from typing import List, Optional, Set
from models import Job
from services.text_utils import remote_guess, make_dedupe_key
from services.job_dates import published_within_days
import config

# Check if the job title contains senior or management terms
def is_senior_title(title: Optional[str]) -> bool:
    if not title:
        return False
    return any(pattern.search(title) for pattern in config.SENIORITY_REGEX)

# Check if title or description matches developer focus keywords
def passes_focus(title: Optional[str], description: Optional[str]) -> bool:
    if not config.TECH_KEYWORDS:
        return True

    text = f" {(title or '').lower()} {(description or '').lower()} "
    return any(keyword in text for keyword in config.TECH_KEYWORDS)

# Filter jobs: keep recent, non-senior, tech-related jobs and remove duplicates
def filter_job_records(records: List[Job]) -> List[Job]:
    filtered: List[Job] = []
    local_seen: Set[str] = set()

    for job in records:
        if not published_within_days(job.published_at):
            continue
        if not job.title:
            continue

        if is_senior_title(job.title):
            continue

        if not passes_focus(job.title, job.description):
            continue

        full_text = f"{job.title} {job.description}".lower()

        job.remote_guess = bool(job.remote_guess or remote_guess(full_text, job.location))

        if not job.dedupe_key:
            job.dedupe_key = make_dedupe_key(job.title, job.company, job.location)

        if job.dedupe_key in local_seen:
            continue

        local_seen.add(job.dedupe_key)
        filtered.append(job)

    return filtered
