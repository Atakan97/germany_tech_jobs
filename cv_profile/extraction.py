"""Turn the model answer into a checked candidate profile."""

import re

from pydantic import ValidationError

from job_analysis.schemas import normalize
from job_analysis.technology_names import expand_technology_name, is_general_skill, normalize_technology_name

from .schemas import (
    CandidateProfile, ModelProfileExtraction, ProfileLanguage, ProfileSeniority, ProfileSkill,
)

# The first answer and one correction after validation errors.
MAX_ATTEMPTS = 2
MAX_QUOTE_LENGTH = 300


class ProfileExtractionError(RuntimeError):
    """The model answer did not pass the checks, even after one correction."""


def seniority_from_years(years_of_experience: int | None) -> ProfileSeniority:
    # This is only a first guess. The user can change it before saving the profile.
    if years_of_experience is None or years_of_experience < 2:
        return "junior"
    if years_of_experience < 6:
        return "mid"
    return "senior"


def find_exact_quote(quote: str, cv_text: str) -> str:
    cleaned_quote = " ".join(quote.split())
    if not cleaned_quote or normalize(cleaned_quote) not in normalize(cv_text):
        raise ValueError(
            f"The evidence quote {quote!r} must be an exact phrase from CV_TEXT. "
            "Do not change, translate or shorten it with ellipses."
        )
    if len(cleaned_quote) > MAX_QUOTE_LENGTH:
        raise ValueError(f"Evidence quotes must have at most {MAX_QUOTE_LENGTH} characters.")
    return cleaned_quote


def name_occurs_in_quote(skill_name: str, quote: str) -> bool:
    # The model may use the CV spelling (Postgres) or the normalized name (PostgreSQL).
    for candidate in {skill_name, normalize_technology_name(skill_name)}:
        if re.search(r"(?<!\w)" + re.escape(candidate) + r"(?!\w)", quote, re.IGNORECASE):
            return True
    return False


def build_skills(extraction: ModelProfileExtraction, cv_text: str) -> list[ProfileSkill]:
    skills = []
    seen_names = set()
    for reference in extraction.skills:
        evidence = find_exact_quote(reference.evidence_quote, cv_text)
        if not name_occurs_in_quote(reference.name, evidence):
            raise ValueError(f"The skill name {reference.name!r} must occur in its evidence quote.")
        for skill_name in expand_technology_name(reference.name):
            if is_general_skill(skill_name) or normalize(skill_name) in seen_names:
                continue
            seen_names.add(normalize(skill_name))
            skills.append(ProfileSkill(name=skill_name, evidence=evidence))
    return skills


def build_languages(extraction: ModelProfileExtraction, cv_text: str) -> list[ProfileLanguage]:
    languages = []
    seen_languages = set()
    for reference in extraction.languages:
        evidence = find_exact_quote(reference.evidence_quote, cv_text)
        if reference.level is not None and normalize(reference.level) not in normalize(evidence):
            raise ValueError(
                f"The level {reference.level!r} must be written in the evidence quote. "
                "Use null when the CV has no level."
            )
        if normalize(reference.language) in seen_languages:
            continue
        seen_languages.add(normalize(reference.language))
        languages.append(ProfileLanguage(
            language=reference.language, level=reference.level, evidence=evidence,
        ))
    return languages


def build_candidate_profile(extraction: ModelProfileExtraction, cv_text: str) -> CandidateProfile:
    return CandidateProfile(
        skills=build_skills(extraction, cv_text),
        languages=build_languages(extraction, cv_text),
        years_of_experience=extraction.years_of_experience,
        seniority=seniority_from_years(extraction.years_of_experience),
        # The CV rarely states these two values. The user sets them while reviewing the profile.
        preferred_locations=[],
        remote_only=False,
    )


def describe_validation_errors(error: ValidationError) -> list[str]:
    return [f"{'.'.join(map(str, item['loc']))}: {item['msg']}"
            for item in error.errors(include_input=False, include_url=False)[:5]]


def extract_candidate_profile(model_client, cv_text: str, request_budget=None) -> CandidateProfile:
    feedback: list[str] = []
    for _attempt in range(MAX_ATTEMPTS):
        answer, _usage = model_client.generate(cv_text, feedback, request_budget)
        try:
            extraction = ModelProfileExtraction.model_validate_json(answer)
            return build_candidate_profile(extraction, cv_text)
        except ValidationError as error:
            feedback = describe_validation_errors(error)
        except ValueError as error:
            feedback = [str(error)]
    raise ProfileExtractionError(
        "The AI answer could not be verified against the CV text. Please try again. "
        "Details: " + " | ".join(feedback)
    )

