"""Compare skill names and find known technologies in a job text."""

import re

from job_analysis.schemas import normalize
from job_analysis.technology_names import TECHNOLOGY_NAMES, expand_technology_name

# "rest" alone is also a normal English word. "rest api" and similar spellings still work.
ALIASES_NOT_SEARCHED_IN_TEXT = {"rest"}


def skill_keys(skill_name: str) -> set[str]:
    """Return keys that are the same for every spelling of a skill.

    "nodejs" and "Node.js" give the same key. "C#/.NET" gives two keys.
    """
    return {normalize(name) for name in expand_technology_name(skill_name)}


def build_alias_pattern(alias: str) -> re.Pattern:
    # (?<!\w) and (?!\w) work like a word border, but they also work for "c#" or "node.js".
    # They stop "java" from matching inside "javascript" and "sql" inside "postgresql".
    return re.compile(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", re.IGNORECASE)


def build_technology_patterns() -> dict[str, list[re.Pattern]]:
    patterns_by_technology: dict[str, list[re.Pattern]] = {}
    for alias, technology in TECHNOLOGY_NAMES.items():
        if alias in ALIASES_NOT_SEARCHED_IN_TEXT:
            continue
        patterns_by_technology.setdefault(technology, []).append(build_alias_pattern(alias))
    return patterns_by_technology


TECHNOLOGY_PATTERNS = build_technology_patterns()


def find_technologies(text: str) -> list[str]:
    """Return the known technologies that the text mentions, each one once."""
    return [
        technology
        for technology, patterns in TECHNOLOGY_PATTERNS.items()
        if any(pattern.search(text) for pattern in patterns)
    ]

