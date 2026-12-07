"""Persist one current analysis request on its collector job."""

from typing import Literal

from pydantic import Field, model_validator

from .batch import job_source_hash, validate_saved_result
from .schemas import AnalysisResult, JobInput, StrictModel


class StoredAnalysis(StrictModel):
    id: str = Field(min_length=1)
    status: Literal["pending", "running", "completed", "failed"]
    job: JobInput
    source_hash: str
    settings: dict
    requested_at: str
    updated_at: str
    worker_id: str | None
    lease_expires_at: int = Field(ge=0)
    next_attempt_at: int = Field(ge=0)
    pending_reason: str | None
    result: AnalysisResult | None

    @model_validator(mode="after")
    def check_state(self):
        if self.source_hash != job_source_hash(self.job):
            raise ValueError("The stored analysis input does not match its source hash.")
        if self.status == "pending":
            if self.result is not None or not self.pending_reason or self.worker_id or self.lease_expires_at:
                raise ValueError("Pending analysis needs a reason and no result or worker.")
        elif self.status == "running":
            if self.result is not None or not self.worker_id or not self.lease_expires_at or self.pending_reason:
                raise ValueError("Running analysis needs a worker lease and no result.")
            if self.next_attempt_at:
                raise ValueError("Running analysis cannot have a scheduled retry.")
        else:
            if self.result is None or self.result.status != self.status:
                raise ValueError("Finished analysis needs a matching result.")
            if self.worker_id or self.lease_expires_at or self.next_attempt_at or self.pending_reason:
                raise ValueError("Finished analysis cannot have an active worker or retry.")
            validate_saved_result(self.result, self.job, self.settings)
        return self
