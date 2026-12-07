"""Score the saved jobs for a profile, sort them and cut out one page."""

from dataclasses import dataclass

from cv_profile.schemas import CandidateProfile
from job_analysis.schemas import JobAnalysis
from services.job_dates import parse_publication_date

from .schemas import JobMatch
from .scoring import score_job_from_text, score_job_with_analysis


@dataclass(frozen=True)
class RankedJob:
    job: dict
    match: JobMatch


@dataclass(frozen=True)
class MatchPage:
    items: list[RankedJob]
    total_count: int
    # None means there are no more jobs after this page.
    next_offset: int | None


def score_job(profile: CandidateProfile, job: dict, analysis: JobAnalysis | None) -> JobMatch:
    # A job without a finished analysis only gets an estimated score from its text.
    if analysis is None:
        return score_job_from_text(profile, job)
    return score_job_with_analysis(profile, job, analysis)


def rank_jobs(profile: CandidateProfile, jobs_with_analysis: list[tuple[dict, JobAnalysis | None]],
              offset: int, limit: int) -> MatchPage:
    scored_jobs = [RankedJob(job, score_job(profile, job, analysis))
                   for job, analysis in jobs_with_analysis]

    # The best score comes first. Newer jobs come first when the score is equal.
    ranked_jobs = sorted(
        scored_jobs,
        key=lambda ranked: (ranked.match.score, parse_publication_date(ranked.job["published_at"])),
        reverse=True,
    )

    end_of_page = offset + limit
    return MatchPage(
        items=ranked_jobs[offset:end_of_page],
        total_count=len(ranked_jobs),
        next_offset=end_of_page if end_of_page < len(ranked_jobs) else None,
    )

