"""Normalize explicit empty bounds only when the source has no duration wording."""

import re

from .preparation import PreparedJob
from .schemas import Experience


DURATION_PATTERN = re.compile(
    r"\b(?:years?|yrs?|jahr(?:e|en)?|jährig\w*|months?|monate?n?|decades?|jahrzehnt\w*)\b|"
    r"\b\d+\s*y\b", re.IGNORECASE,
)
ANNUAL_LEAVE_PATTERN = re.compile(
    r"\b\d+\s+(?:bezahlte\s+)?urlaubstage\s+pro\s+jahr\b|"
    r"\b\d+\s+(?:paid\s+)?(?:vacation|holiday)\s+days\s+(?:per|a)\s+year\b",
    re.IGNORECASE,
)


def build_experience(reference, prepared_job: PreparedJob) -> Experience | None:
    if reference is None:
        return None
    evidence = prepared_job.source_quote(reference.evidence_line, reference.evidence_quote)
    if reference.min_years is None and reference.max_years is None:
        duration_source = ANNUAL_LEAVE_PATTERN.sub("", prepared_job.job.description)
        if DURATION_PATTERN.search(duration_source):
            raise ValueError(
                "The source has duration wording. Copy numeric applicant experience bounds, "
                "or use experience=null if it does not state overall numeric experience."
            )
        # Both bounds are explicitly empty and the source has no duration terms.
        return None
    return Experience(min_years=reference.min_years, max_years=reference.max_years, evidence=evidence)
