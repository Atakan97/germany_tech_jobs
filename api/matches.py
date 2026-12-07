"""Routes that rank saved jobs for a confirmed CV profile and queue top matches for analysis."""

from fastapi import APIRouter, Depends, HTTPException, Path, Query

import config
from cv_profile.service import ProfileService
from job_analysis.service import JobAnalysisService
from job_matching.ranking import MatchPage
from job_matching.service import JobMatchService

from .profiles import PROFILE_ID_PATTERN
from .schemas import JobMatchAnalyzeResponse, JobMatchResponse, JobSummary, MatchedJob


def build_matched_jobs(page: MatchPage, job_service: JobAnalysisService) -> list[MatchedJob]:
    matched_jobs = []
    for ranked in page.items:
        summary = JobSummary.model_validate(ranked.job)
        summary.analysis_status = job_service.analysis_response(ranked.job)["status"]
        matched_jobs.append(MatchedJob(job=summary, match=ranked.match))
    return matched_jobs


def create_match_router(get_profile_service, get_job_service) -> APIRouter:
    router = APIRouter()

    @router.get("/profiles/{profile_id}/matches", response_model=JobMatchResponse)
    def list_matches(profile_id: str = Path(pattern=PROFILE_ID_PATTERN),
                     posted_within_days: int = 7,
                     offset: int = Query(default=0, ge=0),
                     limit: int = Query(default=20, ge=1, le=100),
                     profile_service: ProfileService = Depends(get_profile_service),
                     job_service: JobAnalysisService = Depends(get_job_service)):
        if posted_within_days not in (1, 3, 7):
            raise HTTPException(status_code=422, detail="Choose a publication period of 1, 3 or 7 days.")
        match_service = JobMatchService(job_service, profile_service)
        page = match_service.find_matches(profile_id, posted_within_days, offset, limit)
        return JobMatchResponse(
            items=build_matched_jobs(page, job_service),
            total_count=page.total_count,
            next_offset=page.next_offset,
        )

    @router.post("/profiles/{profile_id}/matches/analyze",
                 response_model=JobMatchAnalyzeResponse, status_code=202)
    def analyze_top_matches(profile_id: str = Path(pattern=PROFILE_ID_PATTERN),
                            posted_within_days: int = 7,
                            offset: int = Query(default=0, ge=0),
                            limit: int = Query(default=20, ge=1, le=100),
                            max_analyses: int = Query(
                                default=config.MATCH_AUTO_ANALYZE_LIMIT,
                                ge=1,
                                le=config.MATCH_AUTO_ANALYZE_LIMIT,
                            ),
                            profile_service: ProfileService = Depends(get_profile_service),
                            job_service: JobAnalysisService = Depends(get_job_service)):
        if posted_within_days not in (1, 3, 7):
            raise HTTPException(status_code=422, detail="Choose a publication period of 1, 3 or 7 days.")
        match_service = JobMatchService(job_service, profile_service)
        queue_summary = match_service.queue_top_matches(profile_id, posted_within_days, max_analyses)
        page = match_service.find_matches(profile_id, posted_within_days, offset, limit)
        return JobMatchAnalyzeResponse(
            items=build_matched_jobs(page, job_service),
            total_count=page.total_count,
            next_offset=page.next_offset,
            queued_count=queue_summary.queued_count,
            pending_count=queue_summary.pending_count,
        )

    return router
