"""Find the best matching saved jobs for a confirmed profile and queue top matches for analysis."""

from dataclasses import dataclass
from datetime import datetime

import config
from cv_profile.service import ProfileService
from job_analysis.schemas import JobAnalysis
from job_analysis.service import JobAnalysisService
from services.job_dates import published_within_days

from .ranking import MatchPage, rank_jobs


@dataclass(frozen=True)
class QueueSummary:
    # How many jobs were added to the analysis queue in this request.
    queued_count: int
    # How many matching jobs are now waiting in the queue or running.
    pending_count: int


def can_analyze_job(job: dict) -> bool:
    """Check whether the job text fits the limits of the AI analyzer."""
    title = job.get("title", "").strip()
    description = job.get("description", "").strip()
    location = job.get("location", "").strip()
    return (1 <= len(title) <= 500
            and 1 <= len(description) <= 8000
            and len(location) <= 500)


class JobMatchService:
    def __init__(self, job_service: JobAnalysisService, profile_service: ProfileService):
        self.job_service = job_service
        self.profile_service = profile_service

    def find_matches(self, profile_id: str, posted_within_days: int, offset: int, limit: int,
                     now: datetime | None = None) -> MatchPage:
        profile = self.profile_service.get_confirmed_profile(profile_id).profile
        recent_jobs = self.get_recent_jobs(posted_within_days, now)
        jobs_with_analysis = [(job, self.read_finished_analysis(job)) for job in recent_jobs]
        return rank_jobs(profile, jobs_with_analysis, offset, limit)

    def queue_top_matches(self, profile_id: str, posted_within_days: int,
                          max_analyses: int = config.MATCH_AUTO_ANALYZE_LIMIT,
                          now: datetime | None = None) -> QueueSummary:
        """Queue up to max_analyses of the highest-ranked unanalyzed jobs for AI analysis."""
        profile = self.profile_service.get_confirmed_profile(profile_id).profile
        recent_jobs = self.get_recent_jobs(posted_within_days, now)
        if not recent_jobs:
            return QueueSummary(queued_count=0, pending_count=0)

        jobs_with_analysis = [(job, self.read_finished_analysis(job)) for job in recent_jobs]
        all_ranked = rank_jobs(profile, jobs_with_analysis, offset=0, limit=len(recent_jobs))

        queued_count = 0
        pending_count = 0
        for index, ranked in enumerate(all_ranked.items):
            status = self.job_service.analysis_response(ranked.job)["status"]
            if status in ("pending", "running"):
                pending_count += 1
            elif (index < max_analyses
                  and status in ("not_requested", "outdated")
                  and can_analyze_job(ranked.job)):
                result = self.job_service.request_analysis(ranked.job["dedupe_key"])
                if result["status"] in ("pending", "running"):
                    queued_count += 1
                    pending_count += 1

        return QueueSummary(queued_count=queued_count, pending_count=pending_count)

    def get_recent_jobs(self, posted_within_days: int, now: datetime | None = None) -> list[dict]:
        return [
            job for job in self.job_service.repository.get_all_jobs()
            if published_within_days(job.get("published_at"), posted_within_days, now)
        ]

    def read_finished_analysis(self, job: dict) -> JobAnalysis | None:
        """Return the analysis of a job, or None when the job has no current finished analysis."""
        response = self.job_service.analysis_response(job)
        if response["status"] != "completed":
            return None
        return response["result"].analysis
