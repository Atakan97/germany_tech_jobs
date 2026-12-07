"""Connect collector jobs to durable analysis requests and worker results."""

import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from pydantic import ValidationError

from storage.analysis_repository import AnalysisRepository, from_dynamodb

from .batch import CachedAnalysis, cache_path_for, job_source_hash, read_cached_analysis, write_json_file
from .records import StoredAnalysis
from .request_budget import RequestBudget, RequestLimitReached
from .schemas import AnalysisResult, JobInput
from .settings import analysis_settings
from .workflow import analyze_job
from services.job_dates import published_within_days

DEFAULT_CACHE_DIRECTORY = Path(__file__).resolve().parent.parent / "artifacts/analysis-cache"
WORKER_LEASE_SECONDS = 600


class JobNotFoundError(RuntimeError):
    pass


class AnalysisConflictError(RuntimeError):
    pass


class AnalysisInputError(RuntimeError):
    pass


def utc_timestamp(seconds=None):
    seconds = time.time() if seconds is None else seconds
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat()


def read_analysis(job_item) -> StoredAnalysis | None:
    if "job_analysis" not in job_item:
        return None
    return StoredAnalysis.model_validate(from_dynamodb(job_item["job_analysis"]))


def analysis_is_current(job_item, record, settings):
    return (record.settings == settings
            and job_item["title"].strip() == record.job.title
            and job_item["description"].strip() == record.job.description
            and job_item.get("location", "").strip() == record.job.location)


class JobAnalysisService:
    def __init__(self, repository, client, cache_directory=DEFAULT_CACHE_DIRECTORY):
        self.repository = repository
        self.analyses = AnalysisRepository(repository.table)
        self.client = client
        self.settings = analysis_settings(client)
        self.cache_directory = Path(cache_directory)

    def get_job(self, job_key):
        item = self.repository.get_job(job_key)
        if item is None or not published_within_days(item.get("published_at")):
            raise JobNotFoundError("The job was not found.")
        return item

    def analysis_response(self, job_item):
        record = read_analysis(job_item)
        response = {"job_key": job_item["dedupe_key"], "status": "not_requested",
                    "requested_at": None, "updated_at": None, "retry_at": None,
                    "message": None, "result": None}
        if record is None:
            return response
        response.update(requested_at=record.requested_at, updated_at=record.updated_at)
        if not analysis_is_current(job_item, record, self.settings):
            response.update(status="outdated", message="The job text or analysis settings changed. Request a new analysis.")
            return response
        response.update(status=record.status, message=record.pending_reason,
                        retry_at=utc_timestamp(record.next_attempt_at) if record.next_attempt_at else None,
                        result=record.result)
        return response

    def request_analysis(self, job_key, retry_failed=False):
        job_item = self.get_job(job_key)
        previous = read_analysis(job_item)
        if previous is not None and analysis_is_current(job_item, previous, self.settings):
            if previous.status != "failed" or not retry_failed:
                return self.analysis_response(job_item)
        try:
            job = JobInput(title=job_item["title"], description=job_item["description"],
                           location=job_item.get("location", ""))
        except ValidationError as error:
            # Let the API explain why this posting cannot enter the analysis queue.
            details = "; ".join(f"{item['loc'][0]}: {item['msg']}" for item in error.errors(include_input=False))
            raise AnalysisInputError(details) from error
        timestamp = utc_timestamp()
        record = StoredAnalysis(
            id=uuid.uuid4().hex, status="pending", job=job, source_hash=job_source_hash(job),
            settings=self.settings, requested_at=timestamp, updated_at=timestamp,
            worker_id=None, lease_expires_at=0, next_attempt_at=0,
            pending_reason="Waiting for the analysis worker.", result=None,
        )
        previous_id = previous.id if previous is not None else None
        if not self.analyses.enqueue(job_item, record, previous_id):
            raise AnalysisConflictError("The job or its analysis changed. Refresh it before requesting again.")
        job_item["job_analysis"] = record.model_dump()
        return self.analysis_response(job_item)

    def process_job(self, job_item, request_budget):
        if not published_within_days(job_item.get("published_at")):
            return "skipped"
        record = read_analysis(job_item)
        if record is None:
            raise ValueError("A worker candidate must have a stored analysis request.")
        now = int(time.time())
        running = StoredAnalysis.model_validate({
            **record.model_dump(), "status": "running", "worker_id": uuid.uuid4().hex,
            "lease_expires_at": now + WORKER_LEASE_SECONDS, "next_attempt_at": 0,
            "updated_at": utc_timestamp(now), "pending_reason": None,
        })
        if not self.analyses.claim(job_item, running, now):
            return "skipped"
        if not analysis_is_current(job_item, record, self.settings):
            result = AnalysisResult(
                status="failed", model=record.settings["model"],
                prompt_version=record.settings["prompt_version"], source_hash=record.source_hash,
                attempts=0, elapsed_seconds=0.0, prompt_tokens=None, output_tokens=None,
                analysis=None, errors=["The job text or analysis settings changed before processing. Request again."],
            )
        else:
            cache_path = cache_path_for(record.job, self.settings, self.cache_directory)
            if cache_path.exists():
                result = read_cached_analysis(cache_path, record.job, self.settings)
            else:
                try:
                    result = analyze_job(record.job, self.client, request_budget)
                except RequestLimitReached as error:
                    # Keep the request durable and let the worker resume after the limit.
                    retry_at = error.retry_at if error.retry_at is not None else time.time() + 60
                    pending = StoredAnalysis.model_validate({
                        **running.model_dump(), "status": "pending", "worker_id": None,
                        "lease_expires_at": 0, "next_attempt_at": int(retry_at) + 1,
                        "updated_at": utc_timestamp(), "pending_reason": str(error),
                    })
                    saved = self.analyses.finish(job_item["dedupe_key"], pending, running.worker_id)
                    return "deferred" if saved else "skipped"
                if result.status == "completed":
                    cached = CachedAnalysis(settings=self.settings, result=result)
                    write_json_file(cache_path, cached.model_dump())
        finished = StoredAnalysis.model_validate({
            **running.model_dump(), "status": result.status, "worker_id": None,
            "lease_expires_at": 0, "updated_at": utc_timestamp(), "result": result,
        })
        saved = self.analyses.finish(job_item["dedupe_key"], finished, running.worker_id)
        return result.status if saved else "skipped"

    def process_pending(self, limit=5, max_requests=10):
        if not 1 <= limit <= 50:
            raise ValueError("limit must be between 1 and 50.")
        budget = RequestBudget(max_requests)
        summary = {"completed": 0, "failed": 0, "deferred": 0, "skipped": 0, "requests_used": 0}
        start_key = None
        processed = 0
        while processed < limit:
            page = self.analyses.list_ready_page(int(time.time()), start_key)
            for item in page["Items"]:
                outcome = self.process_job(item, budget)
                summary[outcome] += 1
                processed += 1
                if outcome == "deferred" or processed == limit:
                    summary["requests_used"] = budget.requests_used
                    return summary
            start_key = page.get("LastEvaluatedKey")
            if start_key is None:
                break
        summary["requests_used"] = budget.requests_used
        return summary
