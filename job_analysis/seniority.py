"""Check clear role labels in a job title."""

import re

from .schemas import Seniority


# Word boundaries keep "internal" from matching "intern".
TITLE_PATTERNS = {
    "intern": r"\b(praktikum|pflichtpraktikum|praktikant(?:in|en)?|praktikant[:*]in|intern|internship)\b",
    "working_student": r"\b(werkstudent(?:in|en)?|werkstudent[:*]in|werkstudium|werkstudierende|working student)\b",
    "junior": r"\bjunior\b",
    "mid": r"\bmid(?:[ -]level)?\b",
    "senior": r"\bsenior\b",
    "lead": r"\blead\b",
}


def extract_title_seniority(title: str) -> Seniority:
    matched_levels = []
    for level, pattern in TITLE_PATTERNS.items():
        if re.search(pattern, title, flags=re.IGNORECASE):
            matched_levels.append(level)

    if len(matched_levels) == 1:
        return Seniority(level=matched_levels[0], evidence=title)
    return Seniority(level="unspecified", evidence=None)


def validate_title_seniority(title: str, reported_level: str) -> None:
    expected = extract_title_seniority(title)
    if expected.level != "unspecified":
        if reported_level != expected.level:
            raise ValueError(
                f"The job title explicitly states {expected.level}. "
                "Use that seniority level and quote the title as evidence."
            )
    elif reported_level != "unspecified":
        raise ValueError(
            "The title has no single clear role level. "
            "Use unspecified seniority with null evidence."
        )
