"""Turn model-selected source line numbers into the public analysis contract."""

from typing import Literal

from pydantic import Field

from .preparation import PreparedJob
from .schemas import JobAnalysis, Language, Remote, Skill, SkillGroup, StrictModel, normalize
from .seniority import extract_title_seniority
from .language_levels import clean_language_level
from .experience_fields import build_experience
from .remote_policy import validate_remote_region, validate_work_mode
from .skill_coverage import find_technology_candidates, technology_occurs_in_quote, validate_individual_skill_context
from .skill_coverage import exclude_context_reference, is_context_only_technology, normalize_group_kind
from .technology_names import expand_technology_name, is_general_skill, normalize_technology_name


class SkillReference(StrictModel):
    name: str = Field(min_length=1)
    evidence_line: int = Field(ge=1)
    evidence_quote: str = Field(min_length=1)


class SkillGroupReference(StrictModel):
    kind: Literal["examples", "alternatives"]
    requirement: Literal["required", "preferred"]
    skills: list[str] = Field(min_length=1)
    evidence_line: int = Field(ge=1)
    evidence_quote: str = Field(min_length=1)


class LanguageReference(StrictModel):
    language: str = Field(min_length=1)
    requirement: Literal["required", "preferred", "not_required", "mentioned"]
    level: str | None
    evidence_line: int = Field(ge=1)
    evidence_quote: str = Field(min_length=1)


class ExperienceReference(StrictModel):
    min_years: int | None = Field(ge=0, le=60)
    max_years: int | None = Field(ge=0, le=60)
    evidence_line: int = Field(ge=1)
    evidence_quote: str = Field(min_length=1)


class RemoteRegionReference(StrictModel):
    name: str = Field(min_length=1)
    evidence_line: int = Field(ge=1)
    evidence_quote: str = Field(min_length=1)


class ExcludedSkillReference(SkillReference):
    reason: str = Field(min_length=1)


class RemoteReference(StrictModel):
    mode: Literal["remote", "hybrid", "onsite", "unspecified"]
    locations: list[RemoteRegionReference]
    evidence_line: int | None = Field(ge=1)
    evidence_quote: str | None


class ModelExtraction(StrictModel):
    required_skills: list[SkillReference]
    preferred_skills: list[SkillReference]
    skill_groups: list[SkillGroupReference]
    excluded_skills: list[ExcludedSkillReference]
    languages: list[LanguageReference]
    experience: ExperienceReference | None
    remote: RemoteReference


def build_skills(references: list[SkillReference], prepared_job: PreparedJob) -> list[Skill]:
    skills = []
    seen_names = set()
    for reference in references:
        evidence = prepared_job.source_quote(reference.evidence_line, reference.evidence_quote)
        for skill_name in expand_technology_name(reference.name):
            if is_general_skill(skill_name):
                continue
            if exclude_context_reference(skill_name, reference.evidence_line, evidence, prepared_job):
                continue
            validate_individual_skill_context(
                skill_name, reference.evidence_quote, prepared_job.source_text(reference.evidence_line),
            )
            name_key = normalize(skill_name)
            if name_key not in seen_names:
                skills.append(Skill(name=skill_name, evidence=evidence))
                seen_names.add(name_key)
    return skills


def build_analysis(extraction: ModelExtraction, prepared_job: PreparedJob) -> JobAnalysis:
    skill_groups = []
    for reference in extraction.skill_groups:
        names = []
        for name in reference.skills:
            names.extend(expand_technology_name(name))
        if any(is_general_skill(name) for name in names):
            raise ValueError("Skill groups need named technologies, not generic domains.")
        group_names = {normalize(name) for name in names}
        evidence = prepared_job.source_quote(reference.evidence_line, reference.evidence_quote)
        if all(exclude_context_reference(name, reference.evidence_line, evidence, prepared_job) for name in names):
            continue
        skill_groups.append(SkillGroup(
            kind=normalize_group_kind(reference.kind, names, evidence),
            requirement=reference.requirement, skills=names, evidence=evidence,
        ))
        source = prepared_job.source_text(reference.evidence_line)
        group_start = source.index(reference.evidence_quote)
        group_end = group_start + len(reference.evidence_quote)
        for skill in extraction.required_skills + extraction.preferred_skills:
            if (skill.evidence_line == reference.evidence_line
                    and group_names.intersection(normalize(name) for name in expand_technology_name(skill.name))):
                prepared_job.source_quote(skill.evidence_line, skill.evidence_quote)
                skill_start = source.index(skill.evidence_quote)
                skill_end = skill_start + len(skill.evidence_quote)
                if skill_start < group_end and group_start < skill_end:
                    raise ValueError(
                        f"{skill.name} is a member of an example or alternative group. "
                        "Do not also list it as an individual skill from the same claim."
                    )

    languages = []
    for reference in extraction.languages:
        evidence = prepared_job.source_quote(reference.evidence_line, reference.evidence_quote)
        languages.append(Language(
            language=reference.language,
            requirement=reference.requirement,
            level=clean_language_level(reference.level, evidence),
            evidence=evidence,
        ))

    experience = build_experience(extraction.experience, prepared_job)

    remote = build_remote(extraction.remote, prepared_job)

    analysis = JobAnalysis(
        required_skills=build_skills(extraction.required_skills, prepared_job),
        preferred_skills=build_skills(extraction.preferred_skills, prepared_job),
        skill_groups=skill_groups,
        languages=languages,
        experience=experience,
        remote=remote,
        seniority=extract_title_seniority(prepared_job.job.title),
    )
    analysis.validate_evidence(prepared_job.job)
    return analysis


def description_quote(prepared_job: PreparedJob, line_number: int, quote: str) -> str:
    evidence = prepared_job.source_quote(line_number, quote)
    if prepared_job.source_lines[line_number - 1].section in {"title", "location"}:
        raise ValueError("Location alone is not evidence of a work arrangement. Use a description line.")
    return evidence


def build_remote(reference: RemoteReference, prepared_job: PreparedJob) -> Remote:
    evidence = None
    if reference.evidence_line is not None:
        if reference.evidence_quote is None:
            raise ValueError("A remote evidence line needs an exact evidence quote.")
        evidence = description_quote(prepared_job, reference.evidence_line, reference.evidence_quote)
        validate_work_mode(reference.mode, evidence)
    elif reference.evidence_quote is not None:
        raise ValueError("Use null remote evidence_quote when evidence_line is null.")
    if reference.mode in {"onsite", "unspecified"} and reference.locations:
        raise ValueError("Onsite and unspecified policies cannot have remote regions.")
    locations = []
    for region in reference.locations:
        region_evidence = description_quote(prepared_job, region.evidence_line, region.evidence_quote)
        validate_remote_region(region.name, region_evidence)
        if normalize(region.name) in {normalize(name) for name in locations}:
            raise ValueError("Remote regions must be unique.")
        locations.append(region.name)
    return Remote(mode=reference.mode, locations=locations, evidence=evidence)


def validate_skill_coverage(extraction: ModelExtraction, prepared_job: PreparedJob,
                            analysis: JobAnalysis) -> None:
    included_names = {skill.name for skill in analysis.required_skills + analysis.preferred_skills}
    for group in analysis.skill_groups:
        included_names.update(group.skills)
    included_names = {normalize_technology_name(name) for name in included_names}
    excluded_names = set()
    for reference in extraction.excluded_skills:
        name = normalize_technology_name(reference.name)
        evidence = prepared_job.source_quote(reference.evidence_line, reference.evidence_quote)
        if not technology_occurs_in_quote(name, evidence):
            raise ValueError(f"Excluded technology {name!r} must occur in its exact source quote.")
        if name in included_names or name in excluded_names:
            raise ValueError(f"{name} cannot be included and excluded, or excluded twice.")
        excluded_names.add(name)
    missing_names = [candidate["name"] for candidate in find_technology_candidates(prepared_job)
                     if candidate["name"] not in included_names | excluded_names
                     and not is_context_only_technology(candidate["name"], prepared_job)]
    if missing_names:
        raise ValueError(
            "Technology candidates need an included skill/group or an excluded_skills entry "
            "with source evidence and a reason: " + ", ".join(missing_names)
        )
