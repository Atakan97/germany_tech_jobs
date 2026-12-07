"""Calculate the match score of one job for one profile.

The score is the share of the possible points that the profile earns, from 0 to 100.
Parts that cannot be rated for a job have no possible points, so they do not change the score.
"""

import config
from cv_profile.schemas import CandidateProfile
from job_analysis.schemas import JobAnalysis
from services.job_search import seniority_from_title

from .components import (
    build_profile_skill_keys, build_skill_requirements, rate_experience, rate_languages,
    rate_seniority, rate_skill_requirements, rate_technologies_in_text, rate_workplace,
)
from .schemas import JobMatch, MatchLabel, ScoreComponent, ScoreKind
from .technologies import find_technologies


def label_for_score(score: int) -> MatchLabel:
    if score >= config.MATCH_STRONG_MIN_SCORE:
        return "strong"
    if score >= config.MATCH_MEDIUM_MIN_SCORE:
        return "medium"
    return "weak"


def job_is_remote(job: dict, analysis: JobAnalysis | None) -> bool:
    # A stated work arrangement in the analysis is more exact than the collector's guess.
    if analysis is not None and analysis.remote.mode != "unspecified":
        return analysis.remote.mode == "remote"
    return job["remote_guess"]


def find_job_level(job: dict, analysis: JobAnalysis | None) -> str:
    if analysis is not None and analysis.seniority.level != "unspecified":
        return analysis.seniority.level
    return seniority_from_title(job["title"])


def build_job_match(score_kind: ScoreKind, components: list[ScoreComponent],
                    matched_skills: list[str], missing_skills: list[str],
                    warnings: list[str]) -> JobMatch:
    points_earned = sum(component.points_earned for component in components)
    # The seniority part is always rated, so there are always possible points.
    points_possible = sum(component.points_possible for component in components)
    score = round(100 * points_earned / points_possible)
    return JobMatch(
        score=score, label=label_for_score(score), score_kind=score_kind,
        components=components, matched_skills=matched_skills,
        missing_skills=missing_skills, warnings=warnings,
    )


def score_job_from_text(profile: CandidateProfile, job: dict) -> JobMatch:
    """Estimate the score from the job text, before the job has an AI analysis."""
    job_text = job["title"] + "\n" + job["description"]
    skills = rate_technologies_in_text(find_technologies(job_text), build_profile_skill_keys(profile))
    seniority = rate_seniority(profile.seniority, find_job_level(job, analysis=None))
    workplace = rate_workplace(profile, job["location"], job_is_remote(job, analysis=None))
    return build_job_match(
        score_kind="estimated",
        components=[skills.component, seniority.component, workplace.component],
        matched_skills=skills.matched_skills,
        missing_skills=skills.missing_skills,
        warnings=seniority.warnings + workplace.warnings,
    )


def score_job_with_analysis(profile: CandidateProfile, job: dict, analysis: JobAnalysis) -> JobMatch:
    """Calculate the score from the requirements that the AI found in the job."""
    profile_skill_keys = build_profile_skill_keys(profile)
    required_skills = rate_skill_requirements(
        "required_skills", config.MATCH_REQUIRED_SKILLS_POINTS,
        build_skill_requirements(analysis.required_skills, analysis.skill_groups, "required"),
        profile_skill_keys,
    )
    preferred_skills = rate_skill_requirements(
        "preferred_skills", config.MATCH_PREFERRED_SKILLS_POINTS,
        build_skill_requirements(analysis.preferred_skills, analysis.skill_groups, "preferred"),
        profile_skill_keys,
    )
    experience = rate_experience(profile.years_of_experience, analysis.experience)
    seniority = rate_seniority(profile.seniority, find_job_level(job, analysis))
    workplace = rate_workplace(profile, job["location"], job_is_remote(job, analysis))
    languages = rate_languages(profile.languages, analysis.languages)
    return build_job_match(
        score_kind="analyzed",
        components=[
            required_skills.component, preferred_skills.component, experience.component,
            seniority.component, workplace.component, languages.component,
        ],
        matched_skills=required_skills.matched_skills + preferred_skills.matched_skills,
        # Only missing required skills are listed. A missing "nice to have" is not a problem.
        missing_skills=required_skills.missing_skills,
        warnings=(experience.warnings + seniority.warnings
                  + workplace.warnings + languages.warnings),
    )

