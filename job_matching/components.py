"""Rate one part of the score at a time: skills, experience, seniority, workplace and languages."""

import re
from dataclasses import dataclass

import config
from cv_profile.schemas import CandidateProfile, ProfileLanguage
from job_analysis.schemas import Experience, Language, Skill, SkillGroup, normalize

from .schemas import ComponentName, ScoreComponent
from .technologies import skill_keys

# Job levels from the analysis and profile levels are compared as steps on one scale.
JOB_LEVEL_RANKS = {
    "intern": 0, "working_student": 0, "junior": 0, "mid": 1, "senior": 2, "lead": 2,
}
PROFILE_LEVEL_RANKS = {"junior": 0, "mid": 1, "senior": 2}
# The share of the points that a profile earns when it is 0, 1 or 2 steps away from the role.
SENIORITY_SHARE_BY_STEPS = {0: 1.0, 1: 0.5, 2: 0.0}
# Two steps away is a clear mismatch, for example a junior profile and a senior role.
CLEAR_SENIORITY_MISMATCH_STEPS = 2

CEFR_LEVELS = ("A1", "A2", "B1", "B2", "C1", "C2")
CEFR_PATTERN = re.compile(r"\b([ABC][12])\b", re.IGNORECASE)
# A language is in the profile, but its level is lower than the required level.
SHARE_FOR_TOO_LOW_LANGUAGE_LEVEL = 0.5


@dataclass(frozen=True)
class SkillRequirement:
    display_name: str
    # One matching key is enough. A group of alternatives has more than one key.
    accepted_keys: frozenset[str]

    def is_met_by(self, profile_skill_keys: set[str]) -> bool:
        return not self.accepted_keys.isdisjoint(profile_skill_keys)


@dataclass(frozen=True)
class SkillRating:
    component: ScoreComponent
    matched_skills: list[str]
    missing_skills: list[str]


@dataclass(frozen=True)
class PartRating:
    component: ScoreComponent
    warnings: list[str]


def build_not_rated_component(name: ComponentName, explanation: str) -> ScoreComponent:
    return ScoreComponent(name=name, points_earned=0, points_possible=0, explanation=explanation)


def build_profile_skill_keys(profile: CandidateProfile) -> set[str]:
    keys: set[str] = set()
    for skill in profile.skills:
        keys |= skill_keys(skill.name)
    return keys


def build_requirement(skill_name: str) -> SkillRequirement:
    return SkillRequirement(skill_name, frozenset(skill_keys(skill_name)))


def build_skill_requirements(skills: list[Skill], skill_groups: list[SkillGroup],
                             requirement: str) -> list[SkillRequirement]:
    """Turn the required or preferred part of a job analysis into a list of requirements."""
    requirements = [build_requirement(skill.name) for skill in skills]
    for group in skill_groups:
        # An "examples" group only gives examples of a technology, so it is not a requirement.
        if group.kind != "alternatives" or group.requirement != requirement:
            continue
        accepted_keys: set[str] = set()
        for skill_name in group.skills:
            accepted_keys |= skill_keys(skill_name)
        requirements.append(SkillRequirement(" or ".join(group.skills), frozenset(accepted_keys)))
    return requirements


def rate_skill_requirements(name: ComponentName, possible_points: float,
                            requirements: list[SkillRequirement],
                            profile_skill_keys: set[str]) -> SkillRating:
    if not requirements:
        component = build_not_rated_component(name, "The posting lists no skills of this kind.")
        return SkillRating(component, matched_skills=[], missing_skills=[])
    met = [item.display_name for item in requirements if item.is_met_by(profile_skill_keys)]
    missing = [item.display_name for item in requirements if not item.is_met_by(profile_skill_keys)]
    component = ScoreComponent(
        name=name,
        points_earned=possible_points * len(met) / len(requirements),
        points_possible=possible_points,
        explanation=f"Your profile covers {len(met)} of {len(requirements)}.",
    )
    return SkillRating(component, matched_skills=met, missing_skills=missing)


def rate_technologies_in_text(technology_names: list[str],
                              profile_skill_keys: set[str]) -> SkillRating:
    """Rate the skills when only the job text is known and the AI analysis is missing."""
    possible_points = config.MATCH_ESTIMATED_SKILLS_POINTS
    if not technology_names:
        # Nothing can be confirmed, so no points are earned. The AI analysis can improve the score.
        component = ScoreComponent(
            name="skills", points_earned=0, points_possible=possible_points,
            explanation="No known technology was found in the posting text.",
        )
        return SkillRating(component, matched_skills=[], missing_skills=[])
    requirements = [build_requirement(name) for name in technology_names]
    return rate_skill_requirements("skills", possible_points, requirements, profile_skill_keys)


def rate_experience(profile_years: int | None, experience: Experience | None) -> PartRating:
    # Only a minimum can be compared. A posting that only states a maximum is not rated.
    if experience is None or experience.min_years is None:
        component = build_not_rated_component("experience", "The posting states no minimum experience.")
        return PartRating(component, warnings=[])
    if profile_years is None:
        component = build_not_rated_component("experience", "Your profile has no years of experience.")
        return PartRating(component, warnings=[])

    possible_points = config.MATCH_EXPERIENCE_POINTS
    minimum_years = experience.min_years
    explanation = f"Your profile has {profile_years} years. The posting asks for {minimum_years}+."
    if profile_years >= minimum_years:
        component = ScoreComponent(name="experience", points_earned=possible_points,
                                   points_possible=possible_points, explanation=explanation)
        return PartRating(component, warnings=[])
    # The profile has fewer years than the minimum, so minimum_years is more than 0 here.
    component = ScoreComponent(
        name="experience", points_earned=possible_points * profile_years / minimum_years,
        points_possible=possible_points, explanation=explanation,
    )
    warning = (f"The posting asks for at least {minimum_years} years of experience. "
               f"Your profile has {profile_years}.")
    return PartRating(component, warnings=[warning])


def rate_seniority(profile_seniority: str, job_level: str) -> PartRating:
    steps_apart = abs(JOB_LEVEL_RANKS[job_level] - PROFILE_LEVEL_RANKS[profile_seniority])
    possible_points = config.MATCH_SENIORITY_POINTS
    component = ScoreComponent(
        name="seniority",
        points_earned=possible_points * SENIORITY_SHARE_BY_STEPS[steps_apart],
        points_possible=possible_points,
        explanation=f"The role looks {job_level.replace('_', ' ')}. Your profile says {profile_seniority}.",
    )
    warnings = []
    if steps_apart >= CLEAR_SENIORITY_MISMATCH_STEPS:
        warnings.append(f"The role looks {job_level.replace('_', ' ')}, but your profile says {profile_seniority}.")
    return PartRating(component, warnings)


def rate_workplace(profile: CandidateProfile, job_location: str, job_is_remote: bool) -> PartRating:
    possible_points = config.MATCH_WORKPLACE_POINTS
    if profile.remote_only:
        if job_is_remote:
            component = ScoreComponent(name="workplace", points_earned=possible_points,
                                       points_possible=possible_points, explanation="The role is remote.")
            return PartRating(component, warnings=[])
        component = ScoreComponent(
            name="workplace", points_earned=0, points_possible=possible_points,
            explanation="You only want remote roles, and this role is not remote.",
        )
        return PartRating(component, warnings=["You only want remote roles, but this role does not say it is remote."])

    if profile.preferred_locations:
        location_matches = any(
            preferred_location.lower() in job_location.lower()
            for preferred_location in profile.preferred_locations
        )
        fits = job_is_remote or location_matches
        component = ScoreComponent(
            name="workplace", points_earned=possible_points if fits else 0,
            points_possible=possible_points,
            explanation="The role is remote or in a preferred location." if fits
            else "The role is not in a preferred location.",
        )
        return PartRating(component, warnings=[])

    component = build_not_rated_component("workplace", "Your profile has no location preference.")
    return PartRating(component, warnings=[])


def cefr_rank(level_text: str | None) -> int | None:
    """Return the position of a CEFR level such as "B2". None means the text has no CEFR level."""
    if level_text is None:
        return None
    match = CEFR_PATTERN.search(level_text)
    if match is None:
        return None
    return CEFR_LEVELS.index(match.group(1).upper())


def language_level_is_too_low(profile_level: str | None, required_level: str | None) -> bool:
    profile_rank = cefr_rank(profile_level)
    required_rank = cefr_rank(required_level)
    # Levels like "fluent" cannot be compared, so they are not treated as too low.
    if profile_rank is None or required_rank is None:
        return False
    return profile_rank < required_rank


def rate_languages(profile_languages: list[ProfileLanguage], job_languages: list[Language]) -> PartRating:
    required_languages = [language for language in job_languages if language.requirement == "required"]
    if not required_languages:
        component = build_not_rated_component("languages", "The posting requires no language.")
        return PartRating(component, warnings=[])

    profile_levels = {normalize(language.language): language.level for language in profile_languages}
    shares = []
    warnings = []
    for required in required_languages:
        key = normalize(required.language)
        if key not in profile_levels:
            shares.append(0.0)
            warnings.append(f"{required.language} is required, but it is not in your profile.")
        elif language_level_is_too_low(profile_levels[key], required.level):
            shares.append(SHARE_FOR_TOO_LOW_LANGUAGE_LEVEL)
            warnings.append(f"{required.language} {required.level} is required. "
                            f"Your profile says {profile_levels[key]}.")
        else:
            shares.append(1.0)

    possible_points = config.MATCH_LANGUAGE_POINTS
    fully_met_count = shares.count(1.0)
    component = ScoreComponent(
        name="languages", points_earned=possible_points * sum(shares) / len(shares),
        points_possible=possible_points,
        explanation=f"Your profile fits {fully_met_count} of {len(shares)} required languages.",
    )
    return PartRating(component, warnings)

