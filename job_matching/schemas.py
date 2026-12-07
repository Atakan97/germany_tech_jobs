"""Data contracts for the match between a profile and a job."""

from typing import Literal

from pydantic import Field

from job_analysis.schemas import StrictModel

MatchLabel = Literal["strong", "medium", "weak"]

# "estimated" uses only the job text. "analyzed" uses the saved AI analysis of the job.
ScoreKind = Literal["estimated", "analyzed"]

ComponentName = Literal[
    "skills", "required_skills", "preferred_skills",
    "experience", "seniority", "workplace", "languages",
]


class ScoreComponent(StrictModel):
    """One part of the score, for example the required skills."""

    name: ComponentName
    points_earned: float = Field(ge=0)
    # 0 means this part could not be rated for this job. It then does not change the score.
    points_possible: float = Field(ge=0)
    explanation: str


class JobMatch(StrictModel):
    score: int = Field(ge=0, le=100)
    label: MatchLabel
    score_kind: ScoreKind
    components: list[ScoreComponent]
    matched_skills: list[str]
    missing_skills: list[str]
    # Hard mismatches are shown as warnings. They do not set the score to zero.
    warnings: list[str]

