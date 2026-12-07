"""Serve collector jobs and durable analysis requests on a local HTTP API."""

import base64
import binascii
import json
from typing import Literal

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import Depends, FastAPI, HTTPException, Path, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from cv_profile.extraction import ProfileExtractionError
from cv_profile.model_client import ProfileModelClient
from cv_profile.service import ProfileNotConfirmedError, ProfileNotFoundError, ProfileService
from cv_profile.text_extraction import CvFileError, CvFileTooLargeError
from job_analysis.cloudflare_client import CloudflareError
from job_analysis.request_budget import RequestLimitReached
from job_analysis.service import (
    AnalysisConflictError, AnalysisInputError, JobAnalysisService, JobNotFoundError,
)
from services.job_search import JobSearchFilters, search_jobs, split_keywords
from storage import JobRepository, ProfileRepository

from .matches import create_match_router
from .profiles import create_profile_router
from .schemas import AnalysisResponse, JobDetail, JobPage, JobSearchResponse, JobSummary
from .settings import allowed_frontend_origins, create_server_client


def encode_cursor(key):
    if key is None:
        return None
    return base64.urlsafe_b64encode(json.dumps(key).encode("utf-8")).decode("ascii")


def decode_cursor(cursor):
    if cursor is None:
        return None
    try:
        decoded = base64.b64decode(cursor, altchars=b"-_", validate=True)
        key = json.loads(decoded)
    except (ValueError, UnicodeError, binascii.Error) as error:
        raise HTTPException(status_code=422, detail="Invalid pagination cursor.") from error
    if (not isinstance(key, dict) or set(key) != {"dedupe_key"}
            or not isinstance(key["dedupe_key"], str) or not 1 <= len(key["dedupe_key"]) <= 2048):
        raise HTTPException(status_code=422, detail="Invalid pagination cursor.")
    return key


def create_app(repository=None, client=None, origins=None,
               profile_repository=None, profile_model_client=None):
    application = FastAPI(title="Germany Tech Jobs API", version="1.0.0")
    application.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_frontend_origins() if origins is None else origins,
        allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["Content-Type"],
        allow_credentials=False,
    )

    def get_service():
        job_repository = repository if repository is not None else JobRepository()
        model_client = client if client is not None else create_server_client()
        return JobAnalysisService(job_repository, model_client)

    def get_profile_service():
        saved_profiles = profile_repository if profile_repository is not None else ProfileRepository()
        model_client = (profile_model_client if profile_model_client is not None
                        else ProfileModelClient(create_server_client()))
        return ProfileService(saved_profiles, model_client)

    async def storage_error(request, error):
        detail = "DynamoDB is unavailable. Check the AWS configuration and table access."
        if isinstance(error, ClientError) and error.response["Error"]["Code"] == "ResourceNotFoundException":
            detail = ("A DynamoDB table was not found. Check the table names. "
                      "The CV profile table is created with create_profiles_table.py.")
        return JSONResponse(status_code=503, content={"detail": detail})

    async def missing_job(request, error):
        return JSONResponse(status_code=404, content={"detail": str(error)})

    async def analysis_conflict(request, error):
        return JSONResponse(status_code=409, content={"detail": str(error)})

    async def profile_not_confirmed(request, error):
        return JSONResponse(status_code=409, content={"detail": str(error)})

    async def invalid_analysis_input(request, error):
        return JSONResponse(status_code=422, content={"detail": str(error)})

    async def invalid_cv_file(request, error):
        return JSONResponse(status_code=422, content={"detail": str(error)})

    async def cv_file_too_large(request, error):
        return JSONResponse(status_code=413, content={"detail": str(error)})

    async def model_service_error(request, error):
        return JSONResponse(status_code=502, content={"detail": str(error)})

    async def model_limit_reached(request, error):
        return JSONResponse(status_code=429, content={"detail": str(error)})

    application.add_exception_handler(ClientError, storage_error)
    application.add_exception_handler(BotoCoreError, storage_error)
    application.add_exception_handler(JobNotFoundError, missing_job)
    application.add_exception_handler(ProfileNotFoundError, missing_job)
    application.add_exception_handler(AnalysisConflictError, analysis_conflict)
    application.add_exception_handler(ProfileNotConfirmedError, profile_not_confirmed)
    application.add_exception_handler(AnalysisInputError, invalid_analysis_input)
    application.add_exception_handler(CvFileError, invalid_cv_file)
    application.add_exception_handler(CvFileTooLargeError, cv_file_too_large)
    application.add_exception_handler(CloudflareError, model_service_error)
    application.add_exception_handler(ProfileExtractionError, model_service_error)
    application.add_exception_handler(RequestLimitReached, model_limit_reached)
    application.include_router(create_profile_router(get_profile_service))
    application.include_router(create_match_router(get_profile_service, get_service))

    @application.get("/health")
    def health():
        return {"status": "ok"}

    @application.get("/jobs", response_model=JobPage)
    def list_jobs(limit: int = Query(default=20, ge=1, le=100),
                  cursor: str | None = Query(default=None, max_length=4096),
                  posted_within_days: int = Query(default=7),
                  service: JobAnalysisService = Depends(get_service)):
        if posted_within_days not in (1, 3, 7):
            raise HTTPException(status_code=422, detail="Choose a publication period of 1, 3 or 7 days.")
        page = service.repository.list_jobs_page(limit, decode_cursor(cursor), posted_within_days)
        items = []
        for item in page["Items"]:
            summary = JobSummary.model_validate(item)
            summary.analysis_status = service.analysis_response(item)["status"]
            items.append(summary)
        return JobPage(items=items, next_cursor=encode_cursor(page.get("LastEvaluatedKey")))

    # This route must stay above "/jobs/{job_key}". Otherwise "search" is read as a job key.
    @application.get("/jobs/search", response_model=JobSearchResponse)
    def search_saved_jobs(keywords: str = Query(default="", max_length=200),
                          location: str = Query(default="", max_length=100),
                          remote_only: bool = False,
                          seniority: Literal["junior", "mid"] | None = None,
                          posted_within_days: int = 7,
                          offset: int = Query(default=0, ge=0),
                          limit: int = Query(default=20, ge=1, le=100),
                          service: JobAnalysisService = Depends(get_service)):
        if posted_within_days not in (1, 3, 7):
            raise HTTPException(status_code=422, detail="Choose a publication period of 1, 3 or 7 days.")
        filters = JobSearchFilters(
            keywords=split_keywords(keywords),
            location=location.strip(),
            remote_only=remote_only,
            seniority=seniority,
            posted_within_days=posted_within_days,
        )
        page = search_jobs(service.repository.get_all_jobs(), filters, offset, limit)
        summaries = []
        for item in page.items:
            summary = JobSummary.model_validate(item)
            summary.analysis_status = service.analysis_response(item)["status"]
            summaries.append(summary)
        return JobSearchResponse(items=summaries, total_count=page.total_count,
                                 next_offset=page.next_offset)

    @application.get("/jobs/{job_key}", response_model=JobDetail)
    def get_job(job_key: str = Path(min_length=1, max_length=128),
                service: JobAnalysisService = Depends(get_service)):
        item = service.get_job(job_key)
        detail = JobDetail.model_validate(item)
        detail.analysis_status = service.analysis_response(item)["status"]
        return detail

    @application.get("/jobs/{job_key}/analysis", response_model=AnalysisResponse)
    def get_analysis(job_key: str = Path(min_length=1, max_length=128),
                     service: JobAnalysisService = Depends(get_service)):
        return service.analysis_response(service.get_job(job_key))

    @application.post("/jobs/{job_key}/analysis", response_model=AnalysisResponse, status_code=202)
    def request_analysis(response: Response, job_key: str = Path(min_length=1, max_length=128),
                         retry_failed: bool = False,
                         service: JobAnalysisService = Depends(get_service)):
        result = service.request_analysis(job_key, retry_failed)
        if result["status"] in {"completed", "failed"}:
            response.status_code = 200
        return result

    return application


app = create_app()
