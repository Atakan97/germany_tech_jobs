"""JSON contracts shared by the analyzer and a future HTTP API."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class JobInput(StrictModel):
    title: str = Field(min_length=1, max_length=500)
    description: str = Field(min_length=1, max_length=8000)
    location: str = Field(default="", max_length=500)

    def source_text(self) -> str:
        return f"{self.title}\n{self.location}\n{self.description}"


class Skill(StrictModel):
    name: str = Field(min_length=1)
    evidence: str = Field(min_length=1, description="Exact supporting quote from the job.")


class SkillGroup(StrictModel):
    kind: Literal["examples", "alternatives"]
    requirement: Literal["required", "preferred"]
    skills: list[str] = Field(min_length=1)
    evidence: str = Field(min_length=1)

    @model_validator(mode="after")
    def check_members(self):
        names = [normalize(name) for name in self.skills]
        if any(not name for name in names) or len(names) != len(set(names)):
            raise ValueError("A skill group needs non-empty, unique technology names.")
        if self.kind == "alternatives" and len(names) < 2:
            raise ValueError("An alternative group needs at least two named technologies.")
        return self


class Language(StrictModel):
    language: str = Field(min_length=1, description="Language name in English.")
    requirement: Literal["required", "preferred", "not_required", "mentioned"]
    level: str | None = Field(description="Explicit level such as B2 or fluent; null if absent.")
    evidence: str = Field(min_length=1)

    @model_validator(mode="after")
    def check_level(self):
        if self.level is not None and normalize(self.level) in {
            "", "null", "none", "unknown", "unspecified", "not specified",
        }:
            raise ValueError("Use JSON null when the language level is not stated.")
        return self


class Experience(StrictModel):
    min_years: int | None = Field(ge=0, le=60)
    max_years: int | None = Field(ge=0, le=60)
    evidence: str = Field(min_length=1)

    @model_validator(mode="after")
    def check_range(self):
        if self.min_years is None and self.max_years is None:
            raise ValueError("Use null experience when no numeric experience is stated.")
        if (self.min_years is not None and self.max_years is not None
                and self.min_years > self.max_years):
            raise ValueError("min_years cannot exceed max_years.")
        return self


class Remote(StrictModel):
    mode: Literal["remote", "hybrid", "onsite", "unspecified"]
    locations: list[str] = Field(description="Explicit remote work regions; [] when absent.")
    evidence: str | None

    @model_validator(mode="after")
    def check_evidence(self):
        if self.mode == "unspecified":
            if self.evidence is not None or self.locations:
                raise ValueError("Unspecified remote policy needs null evidence and empty locations.")
        elif not self.evidence:
            raise ValueError("A stated remote policy requires evidence.")
        return self


class Seniority(StrictModel):
    level: Literal["intern", "working_student", "junior", "mid", "senior", "lead", "unspecified"]
    evidence: str | None

    @model_validator(mode="after")
    def check_evidence(self):
        if (self.level == "unspecified") != (self.evidence is None):
            raise ValueError("Use null evidence only for unspecified seniority.")
        if self.evidence is not None and not self.evidence:
            raise ValueError("Seniority evidence cannot be empty.")
        return self


class JobAnalysis(StrictModel):
    required_skills: list[Skill]
    preferred_skills: list[Skill]
    # Older saved analyses do not have groups. Their settings mark them as outdated.
    skill_groups: list[SkillGroup] = Field(default_factory=list)
    languages: list[Language]
    experience: Experience | None
    remote: Remote
    seniority: Seniority

    @model_validator(mode="after")
    def check_duplicates(self):
        required = [normalize(item.name) for item in self.required_skills]
        preferred = [normalize(item.name) for item in self.preferred_skills]
        languages = [normalize(item.language) for item in self.languages]
        if len(set(required)) != len(required) or len(set(preferred)) != len(preferred):
            raise ValueError("A skill may appear only once in each list.")
        if set(required) & set(preferred):
            raise ValueError("A skill cannot be both required and preferred.")
        if len(set(languages)) != len(languages):
            raise ValueError("Each language must have exactly one requirement entry.")
        return self

    def validate_evidence(self, job: JobInput) -> None:
        source = normalize(job.source_text())
        quotes = [item.evidence for item in self.required_skills + self.preferred_skills]
        quotes.extend(group.evidence for group in self.skill_groups)
        quotes.extend(item.evidence for item in self.languages)
        quotes.extend(item for item in (
            self.experience.evidence if self.experience else None,
            self.remote.evidence, self.seniority.evidence,
        ) if item is not None)
        for quote in quotes:
            if normalize(quote) not in source:
                raise ValueError("Evidence must be a verbatim excerpt from the supplied job; "
                                 f"copy the original wording for: {quote[:160]!r}")


def normalize(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().casefold()


class AnalysisResult(StrictModel):
    status: Literal["completed", "failed"]
    model: str
    prompt_version: str
    source_hash: str
    attempts: int
    elapsed_seconds: float
    prompt_tokens: int | None
    output_tokens: int | None
    analysis: JobAnalysis | None
    errors: list[str]

    @model_validator(mode="after")
    def check_status(self):
        if self.status == "completed" and (self.analysis is None or self.errors):
            raise ValueError("A completed result needs an analysis and no errors.")
        if self.status == "failed" and (self.analysis is not None or not self.errors):
            raise ValueError("A failed result needs errors and no analysis.")
        return self
