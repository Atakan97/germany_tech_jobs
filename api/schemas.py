"""Response contracts for the React/TypeScript frontend."""

from typing import Literal

from pydantic import BaseModel, field_validator, model_validator

from job_analysis.schemas import AnalysisResult
from job_matching.schemas import JobMatch
from services.job_dates import parse_publication_date

AnalysisStatus = Literal["not_requested", "pending", "running", "completed", "failed", "outdated"]


class JobSummary(BaseModel):
    dedupe_key: str
    job_id: str
    source: str
    title: str
    company: str
    location: str
    remote_guess: bool
    job_link: str
    published_at: str | None = None
    analysis_status: AnalysisStatus = "not_requested"
    source_link_status: Literal["unchecked", "available", "unavailable", "check_failed"] = "unchecked"
    source_link_checked_at: str | None = None

    @model_validator(mode="before")
    @classmethod
    def read_source_link_check(cls, value):
        item = dict(value)
        check = item.get("source_link_check")
        if check is not None and check["url"] == item["job_link"]:
            item["source_link_status"] = check["status"]
            item["source_link_checked_at"] = check["checked_at"]
        return item

    @field_validator("published_at", mode="before")
    @classmethod
    def normalize_publication_date(cls, value):
        return parse_publication_date(value).isoformat() if value is not None else None


class JobDetail(JobSummary):
    description: str
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    contract_time: str | None = None
    category: str | None = None
    first_seen_at: str | None = None


class JobPage(BaseModel):
    items: list[JobSummary]
    next_cursor: str | None


class JobSearchResponse(BaseModel):
    items: list[JobSummary]
    # Number of all jobs that match the filters, not only the jobs on this page.
    total_count: int
    # Send this value as "offset" to load the next page. None means the last page.
    next_offset: int | None


class MatchedJob(BaseModel):
    job: JobSummary
    match: JobMatch


class JobMatchResponse(BaseModel):
    # The best match comes first.
    items: list[MatchedJob]
    # Number of all jobs in the publication period, not only the jobs on this page.
    total_count: int
    next_offset: int | None


class JobMatchAnalyzeResponse(JobMatchResponse):
    # How many jobs were added to the analysis queue in this request.
    queued_count: int
    # How many matching jobs are now waiting in the queue or running.
    pending_count: int


class AnalysisResponse(BaseModel):
    job_key: str
    status: AnalysisStatus
    requested_at: str | None
    updated_at: str | None
    retry_at: str | None
    message: str | None
    result: AnalysisResult | None
