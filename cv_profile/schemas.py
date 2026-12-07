"""Data contracts for the CV profile: the model output, the saved profile and the API record."""

from typing import Literal

from pydantic import Field, field_validator, model_validator

from job_analysis.schemas import StrictModel, normalize

MAX_SKILLS = 60
MAX_LANGUAGES = 10
MAX_PREFERRED_LOCATIONS = 10
MAX_TEXT_LENGTH = 100
MAX_EVIDENCE_LENGTH = 500

ProfileSeniority = Literal["junior", "mid", "senior"]


class ModelSkillReference(StrictModel):
    name: str = Field(min_length=1)
    evidence_quote: str = Field(min_length=1)


class ModelLanguageReference(StrictModel):
    language: str = Field(min_length=1)
    level: str | None
    evidence_quote: str = Field(min_length=1)


class ModelProfileExtraction(StrictModel):
    """The JSON that the model returns. Python checks every quote before it is used."""

    skills: list[ModelSkillReference]
    languages: list[ModelLanguageReference]
    years_of_experience: int | None = Field(ge=0, le=60)


class ProfileSkill(StrictModel):
    name: str = Field(min_length=1, max_length=MAX_TEXT_LENGTH)
    # A skill that the user adds by hand has no quote from the CV.
    evidence: str | None = Field(max_length=MAX_EVIDENCE_LENGTH)


class ProfileLanguage(StrictModel):
    language: str = Field(min_length=1, max_length=MAX_TEXT_LENGTH)
    level: str | None = Field(max_length=MAX_TEXT_LENGTH)
    evidence: str | None = Field(max_length=MAX_EVIDENCE_LENGTH)


class CandidateProfile(StrictModel):
    """The profile that the user reviews and saves. Later job matching reads it."""

    skills: list[ProfileSkill] = Field(max_length=MAX_SKILLS)
    languages: list[ProfileLanguage] = Field(max_length=MAX_LANGUAGES)
    years_of_experience: int | None = Field(ge=0, le=60)
    seniority: ProfileSeniority
    preferred_locations: list[str] = Field(max_length=MAX_PREFERRED_LOCATIONS)
    remote_only: bool

    @field_validator("preferred_locations")
    @classmethod
    def check_locations(cls, locations: list[str]) -> list[str]:
        for location in locations:
            if not 1 <= len(location) <= MAX_TEXT_LENGTH:
                raise ValueError(f"A location needs 1 to {MAX_TEXT_LENGTH} characters.")
        return locations

    @model_validator(mode="after")
    def check_duplicates(self):
        skill_names = [normalize(skill.name) for skill in self.skills]
        language_names = [normalize(language.language) for language in self.languages]
        if len(set(skill_names)) != len(skill_names):
            raise ValueError("A skill may appear only once.")
        if len(set(language_names)) != len(language_names):
            raise ValueError("A language may appear only once.")
        return self


class MaskingSummary(StrictModel):
    """How many items were replaced before the CV text was sent to the model."""

    emails: int = Field(ge=0)
    phone_numbers: int = Field(ge=0)
    links: int = Field(ge=0)


class ProfileRecord(StrictModel):
    profile_id: str
    status: Literal["draft", "confirmed"]
    created_at: str
    updated_at: str
    # The profile is deleted automatically after this UTC time.
    expires_at: str
    profile: CandidateProfile
    masking: MaskingSummary

