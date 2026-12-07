"""Keep the stated proficiency phrase without changing it into a guessed level."""

import re

from .schemas import normalize


CEFR_PATTERN = re.compile(r"\b[ABC][12](?:\s*[-/]\s*[ABC][12])?\b", re.IGNORECASE)
PROFICIENCY_PATTERN = re.compile(
    r"\b(?:high proficiency|very good|good\s*(?:-|to)\s*very good|"
    r"gut(?:e|en|er|es|em)?\s*-\s*sehr gut(?:e|en|er|es|em)?|"
    r"sehr gut(?:e|en|er|es|em)?|flie(?:ß|ss)end\w*|"
    r"fluent|proficient|proficiency|good|gut(?:e|en|er|es|em)?|sicher)\b",
    re.IGNORECASE,
)


def clean_language_level(level: str | None, evidence: str) -> str | None:
    if level is None:
        if CEFR_PATTERN.search(evidence) or PROFICIENCY_PATTERN.search(evidence):
            raise ValueError("The language quote states proficiency. Copy its level instead of null.")
        return None
    if normalize(level) not in normalize(evidence):
        raise ValueError("The language level must occur in its quote. Do not translate it or guess a CEFR level.")
    match = CEFR_PATTERN.search(level)
    if match is None:
        match = PROFICIENCY_PATTERN.search(level)
    if match is not None:
        return match.group()
    # Keep other stated levels, such as a local exam name.
    return level
