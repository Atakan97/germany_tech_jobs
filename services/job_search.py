"""Filter, rank and page saved jobs for the manual job search."""

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal

import config
from services.job_dates import parse_publication_date, published_within_days

Seniority = Literal["junior", "mid"]

# A keyword in the title is worth more than a keyword in the description.
TITLE_MATCH_POINTS = 3
OTHER_TEXT_MATCH_POINTS = 1

# Matches a junior word only as a whole word, so "intern" does not match "international".
JUNIOR_TITLE_PATTERN = re.compile(
    r"\b(" + "|".join(re.escape(word) for word in config.JUNIOR_KEYWORDS) + r")\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class JobSearchFilters:
    keywords: tuple[str, ...] = ()
    location: str = ""
    remote_only: bool = False
    seniority: Seniority | None = None
    posted_within_days: int = 7


@dataclass(frozen=True)
class JobSearchPage:
    items: list[dict]
    total_count: int
    # None means there are no more jobs after this page.
    next_offset: int | None


def split_keywords(keyword_text: str) -> tuple[str, ...]:
    """Turn "python, spring boot" into ("python", "spring boot")."""
    keywords = (keyword.strip() for keyword in keyword_text.split(","))
    return tuple(keyword for keyword in keywords if keyword)


def build_keyword_pattern(keyword: str) -> re.Pattern:
    # (?<!\w) and (?!\w) work like a word border, but they also work for "c#" or "node.js".
    # They stop "java" from matching inside "javascript".
    return re.compile(r"(?<!\w)" + re.escape(keyword) + r"(?!\w)", re.IGNORECASE)


def count_keyword_points(keyword_pattern: re.Pattern, job: dict) -> int:
    points = 0
    if keyword_pattern.search(job["title"]):
        points += TITLE_MATCH_POINTS
    company_and_description = job["company"] + "\n" + job["description"]
    if keyword_pattern.search(company_and_description):
        points += OTHER_TEXT_MATCH_POINTS
    return points


def matches_all_keywords(job: dict, keyword_patterns: list[re.Pattern]) -> bool:
    return all(count_keyword_points(pattern, job) > 0 for pattern in keyword_patterns)


def calculate_relevance(job: dict, keyword_patterns: list[re.Pattern]) -> int:
    return sum(count_keyword_points(pattern, job) for pattern in keyword_patterns)


def matches_location(job: dict, location: str) -> bool:
    # An empty location text is part of every location, so it matches all jobs.
    return location.lower() in job["location"].lower()


def seniority_from_title(job_title: str) -> Seniority:
    # Senior titles are removed when jobs are collected.
    # So every job without a junior word in its title is treated as mid level.
    return "junior" if JUNIOR_TITLE_PATTERN.search(job_title) else "mid"


def matches_seniority(job: dict, seniority: Seniority | None) -> bool:
    if seniority is None:
        return True
    return seniority_from_title(job["title"]) == seniority


def job_matches_filters(job: dict, filters: JobSearchFilters,
                        keyword_patterns: list[re.Pattern], current_time: datetime) -> bool:
    return (
        published_within_days(job.get("published_at"), filters.posted_within_days, current_time)
        and matches_location(job, filters.location)
        and (not filters.remote_only or job["remote_guess"])
        and matches_seniority(job, filters.seniority)
        and matches_all_keywords(job, keyword_patterns)
    )


def search_jobs(jobs: list[dict], filters: JobSearchFilters, offset: int, limit: int,
                now: datetime | None = None) -> JobSearchPage:
    current_time = datetime.now(timezone.utc) if now is None else now
    keyword_patterns = [build_keyword_pattern(keyword) for keyword in filters.keywords]

    matching_jobs = [job for job in jobs
                     if job_matches_filters(job, filters, keyword_patterns, current_time)]

    # The best keyword match comes first. Newer jobs come first when the relevance is equal.
    ranked_jobs = sorted(
        matching_jobs,
        key=lambda job: (calculate_relevance(job, keyword_patterns),
                         parse_publication_date(job["published_at"])),
        reverse=True,
    )

    end_of_page = offset + limit
    return JobSearchPage(
        items=ranked_jobs[offset:end_of_page],
        total_count=len(ranked_jobs),
        next_offset=end_of_page if end_of_page < len(ranked_jobs) else None,
    )

