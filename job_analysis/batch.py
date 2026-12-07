"""Save completed analyses and leave jobs pending when the request budget is used."""

import hashlib
import json
import time
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from .preparation import prepare_job
from .request_budget import RequestBudget, RequestLimitReached
from .schemas import AnalysisResult, JobInput, StrictModel
from .seniority import validate_title_seniority
from .settings import analysis_settings
from .workflow import analyze_job


class BatchItem(StrictModel):
    job: JobInput
    status: Literal["pending", "completed", "failed"]
    from_cache: bool
    result: AnalysisResult | None
    pending_reason: str | None

    @model_validator(mode="after")
    def check_status(self):
        if self.status == "pending":
            if self.result is not None or self.from_cache or not self.pending_reason:
                raise ValueError("A pending job needs a reason and cannot have a result.")
        elif self.result is None or self.result.status != self.status or self.pending_reason is not None:
            raise ValueError("A processed job needs a matching result and no pending reason.")
        if self.from_cache and self.status != "completed":
            raise ValueError("Only completed analyses may come from the cache.")
        return self


class BatchReport(StrictModel):
    settings: dict
    max_requests: int = Field(ge=0)
    requests_used: int = Field(ge=0)
    finished: bool
    completed: int = Field(ge=0)
    failed: int = Field(ge=0)
    pending: int = Field(ge=0)
    cache_hits: int = Field(ge=0)
    jobs: list[BatchItem]


class CachedAnalysis(StrictModel):
    settings: dict
    result: AnalysisResult


def job_source_hash(job: JobInput) -> str:
    return hashlib.sha256(job.model_dump_json().encode("utf-8")).hexdigest()


def cache_path_for(job: JobInput, settings: dict, cache_directory: Path) -> Path:
    cache_input = {"source_hash": job_source_hash(job), "settings": settings}
    cache_key = hashlib.sha256(json.dumps(cache_input, sort_keys=True).encode("utf-8")).hexdigest()
    return cache_directory / f"{cache_key}.json"


def write_json_file(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    temporary_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary_path.replace(path)


def validate_saved_result(result: AnalysisResult, job: JobInput, settings: dict) -> None:
    if (result.source_hash != job_source_hash(job) or result.model != settings["model"]
            or result.prompt_version != settings["prompt_version"]):
        raise ValueError("The saved result has different input or model settings.")
    if result.status == "completed":
        prepared_job = prepare_job(job)
        result.analysis.validate_evidence(prepared_job.job)
        validate_title_seniority(prepared_job.job.title, result.analysis.seniority.level)


def read_cached_analysis(path: Path, job: JobInput, settings: dict) -> AnalysisResult:
    saved = CachedAnalysis.model_validate_json(path.read_text(encoding="utf-8-sig"))
    if saved.settings != settings or saved.result.status != "completed":
        raise ValueError("The cache entry has different settings or an unsuccessful analysis.")
    validate_saved_result(saved.result, job, settings)
    return saved.result


def create_batch_report(settings: dict, items: list[BatchItem], budget: RequestBudget) -> BatchReport:
    pending_count = sum(item.status == "pending" for item in items)
    return BatchReport(
        settings=settings,
        max_requests=budget.max_requests,
        requests_used=budget.requests_used,
        finished=pending_count == 0,
        completed=sum(item.status == "completed" for item in items),
        failed=sum(item.status == "failed" for item in items),
        pending=pending_count,
        cache_hits=sum(item.from_cache for item in items),
        jobs=items,
    )


def read_saved_batch(path: Path, jobs: list[JobInput], settings: dict) -> list[BatchItem]:
    saved = BatchReport.model_validate_json(path.read_text(encoding="utf-8-sig"))
    if saved.settings != settings:
        raise ValueError("Cannot resume: analysis settings changed. Use a new output file.")
    if [item.job for item in saved.jobs] != jobs:
        raise ValueError("Cannot resume: job inputs or their order changed. Use a new output file.")
    for item in saved.jobs:
        if item.result is not None:
            validate_saved_result(item.result, item.job, settings)
    return saved.jobs


def analyze_jobs(jobs: list[JobInput], client, cache_directory: Path, report_path: Path,
                 max_requests=10, resume=False, pause_seconds=0) -> BatchReport:
    if not jobs:
        raise ValueError("The batch must contain at least one job.")
    if not 0 <= pause_seconds <= 60:
        raise ValueError("Pause must be between 0 and 60 seconds.")
    budget = RequestBudget(max_requests)
    settings = analysis_settings(client)
    if resume:
        items = read_saved_batch(report_path, jobs, settings)
    else:
        items = [BatchItem(job=job, status="pending", from_cache=False, result=None,
                           pending_reason="Not processed yet.") for job in jobs]
    report = create_batch_report(settings, items, budget)
    write_json_file(report_path, report.model_dump())

    deferred_reason = None
    for index, item in enumerate(items):
        if item.status != "pending":
            continue
        cache_path = cache_path_for(item.job, settings, cache_directory)
        if cache_path.exists():
            result = read_cached_analysis(cache_path, item.job, settings)
            items[index] = BatchItem(job=item.job, status="completed", from_cache=True,
                                     result=result, pending_reason=None)
        elif deferred_reason is not None or budget.requests_used >= budget.max_requests:
            items[index] = BatchItem(job=item.job, status="pending", from_cache=False, result=None,
                                     pending_reason=deferred_reason or "Request limit reached. Resume this batch later.")
        else:
            if pause_seconds and budget.requests_used:
                time.sleep(pause_seconds)
            try:
                result = analyze_job(item.job, client, request_budget=budget)
            except RequestLimitReached as error:
                # Keep checking the cache, but stop new requests until a later run.
                deferred_reason = str(error)
                items[index] = BatchItem(job=item.job, status="pending", from_cache=False,
                                         result=None, pending_reason=str(error))
            else:
                if result.status == "completed":
                    cached = CachedAnalysis(settings=settings, result=result)
                    write_json_file(cache_path, cached.model_dump())
                items[index] = BatchItem(job=item.job, status=result.status, from_cache=False,
                                         result=result, pending_reason=None)
        report = create_batch_report(settings, items, budget)
        write_json_file(report_path, report.model_dump())
    return report
