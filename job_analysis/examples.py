"""Ten hand-authored fixtures, not scraped postings or model-generated labels."""

from dataclasses import dataclass

from .schemas import JobInput, normalize


NAME_ALIASES = {
    "eu": "european union",
    "deutschland": "germany",
    "react.js": "react",
    "reactjs": "react",
    "nextjs": "next.js",
    "nodejs": "node.js",
    "rx.js": "rxjs",
    "tailwind": "tailwind css",
    "apache kafka": "kafka",
    "apache nifi": "nifi",
    "apache airflow": "airflow",
    "google cloud": "gcp",
    "google cloud platform": "gcp",
    "microsoft azure": "azure",
    "amazon web services": "aws",
    "lambda": "aws lambda",
    "aws ecs": "amazon ecs",
    "ecs": "amazon ecs",
    "postgres": "postgresql",
    "rest api": "rest",
    "rest apis": "rest",
    "restful apis": "rest",
    "graphql apis": "graphql",
    "ci/cd pipelines": "ci/cd",
    "ci cd": "ci/cd",
    "gitlab ci": "gitlab ci/cd",
    "strapi cms": "strapi",
    "oracle pl/sql": "pl/sql",
    "google cloud pub/sub": "gcp pub/sub",
    "pub/sub": "gcp pub/sub",
    "cloud storage": "gcp cloud storage",
    "google cloud storage": "gcp cloud storage",
}

LANGUAGE_LEVEL_ALIASES = {
    # The text normalizer changes ß to ss.
    "fliessende": "fluent",
    "fliessenden": "fluent",
    "fliessend": "fluent",
    "sehr gut": "very good",
    "sehr gute": "very good",
    "gut": "good",
    "gute": "good",
    "proficiency": "proficient",
}


def normalize_language_level(level):
    if level is None:
        return None
    normalized_level = normalize(level)
    return LANGUAGE_LEVEL_ALIASES.get(normalized_level, normalized_level)


@dataclass(frozen=True)
class Example:
    name: str
    job: JobInput
    expected: dict


def example(name, title, description, **expected):
    defaults = {"required_skills": [], "preferred_skills": [], "languages": {},
                "skill_groups": [],
                "experience": None, "remote_mode": "unspecified",
                "remote_locations": [], "seniority": "unspecified"}
    return Example(name, JobInput(title=title, description=description), defaults | expected)


EXAMPLES = [
    example("en_required", "Junior Java Developer",
            "Requirements: Java and Spring Boot. Python is a nice-to-have. "
            "English is required. German is not required. At least 2 years of professional "
            "experience. Fully remote from Germany only.",
            required_skills=["Java", "Spring Boot"], preferred_skills=["Python"],
            languages={"English": "required", "German": "not_required"},
            experience=[2, None], remote_mode="remote", remote_locations=["Germany"],
            seniority="junior"),
    example("en_negation", "Software Developer",
            "Requirements: Python. We do not use Java. This is not a remote position. "
            "Fluent English is required.", required_skills=["Python"],
            languages={"English": "required"}, language_levels={"English": "fluent"},
            remote_mode="onsite"),
    example("en_hybrid", "Backend Engineer",
            "Requirements: Python and PostgreSQL. Docker is optional. Hybrid work, "
            "two days per week in our Berlin office. German B2 is required.",
            required_skills=["Python", "PostgreSQL"], preferred_skills=["Docker"],
            languages={"German": "required"}, language_levels={"German": "B2"},
            remote_mode="hybrid"),
    example("en_unspecified", "Software Developer",
            "Help our team build reliable software for our customers."),
    example("en_senior", "Senior Backend Engineer",
            "Requirements: Java. At least 5 years of professional experience. "
            "English is preferred. Remote work worldwide.", required_skills=["Java"],
            languages={"English": "preferred"}, experience=[5, None],
            remote_mode="remote", remote_locations=["worldwide"], seniority="senior"),
    example("de_required", "Junior Softwareentwickler",
            "Anforderungen: Java und Spring Boot. Python ist von Vorteil. Englisch ist "
            "erforderlich. Deutschkenntnisse sind nicht erforderlich. Mindestens 2 Jahre "
            "Berufserfahrung. Remote-Arbeit ausschließlich aus Deutschland.",
            required_skills=["Java", "Spring Boot"], preferred_skills=["Python"],
            languages={"English": "required", "German": "not_required"},
            experience=[2, None], remote_mode="remote", remote_locations=["Germany"],
            seniority="junior"),
    example("de_onsite", "Softwareentwickler",
            "Anforderungen: C# und ASP.NET. Deutsch C1 ist zwingend erforderlich. "
            "Die Tätigkeit findet vor Ort statt; Homeoffice ist nicht möglich.",
            required_skills=["C#", "ASP.NET"], languages={"German": "required"},
            language_levels={"German": "C1"}, remote_mode="onsite"),
    example("de_hybrid", "Frontend Entwickler",
            "Anforderungen: TypeScript und React. Next.js ist wünschenswert. Hybrides "
            "Arbeiten mit zwei Bürotagen pro Woche. Englisch ist erforderlich.",
            required_skills=["TypeScript", "React"], preferred_skills=["Next.js"],
            languages={"English": "required"}, remote_mode="hybrid"),
    example("de_experience", "Backend Entwickler",
            "Anforderungen: Python. Du bringst 2 bis 4 Jahre Berufserfahrung mit. "
            "Deutsch ist von Vorteil. Vollständig remote innerhalb der EU.",
            required_skills=["Python"], languages={"German": "preferred"},
            experience=[2, 4], remote_mode="remote", remote_locations=["European Union"]),
    example("de_intern", "Praktikum Softwareentwicklung",
            "Anforderungen: Python. Docker ist optional. Englischkenntnisse sind "
            "erforderlich.", required_skills=["Python"], preferred_skills=["Docker"],
            languages={"English": "required"}, seniority="intern"),
]


def compare_analysis(analysis, expected):
    def names(items):
        return {NAME_ALIASES.get(normalize(item), normalize(item)) for item in items}

    actual_languages = {normalize(item.language): item.requirement for item in analysis.languages}
    checks = {
        "required_skills": names(item.name for item in analysis.required_skills)
                           == names(expected["required_skills"]),
        "preferred_skills": names(item.name for item in analysis.preferred_skills)
                            == names(expected["preferred_skills"]),
        "languages": actual_languages == {normalize(key): value
                                           for key, value in expected["languages"].items()},
        "experience": ([analysis.experience.min_years, analysis.experience.max_years]
                       if analysis.experience else None) == expected["experience"],
        "remote_mode": analysis.remote.mode == expected["remote_mode"],
        "remote_locations": names(analysis.remote.locations) == names(expected["remote_locations"]),
        "seniority": analysis.seniority.level == expected["seniority"],
    }
    actual_groups = sorted(
        (group.kind, group.requirement, tuple(sorted(names(group.skills))))
        for group in analysis.skill_groups
    )
    expected_groups = sorted(
        (group["kind"], group["requirement"], tuple(sorted(names(group["skills"]))))
        for group in expected.get("skill_groups", [])
    )
    checks["skill_groups"] = actual_groups == expected_groups
    levels = {normalize(item.language): item.level for item in analysis.languages}
    expected_levels = {language: None for language in expected["languages"]}
    expected_levels.update(expected.get("language_levels", {}))
    for language, level in expected_levels.items():
        language_name = normalize(language)
        observed = levels.get(language_name)
        checks[f"level_{language}"] = (
            language_name in levels
            and normalize_language_level(observed) == normalize_language_level(level)
        )
    return checks
