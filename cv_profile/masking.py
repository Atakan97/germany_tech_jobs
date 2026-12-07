"""Replace e-mail addresses, phone numbers and links before the CV text leaves this computer.

This is a best-effort step. Names and postal addresses are not detected.
"""

import re
from dataclasses import dataclass

from .schemas import MaskingSummary

EMAIL_PLACEHOLDER = "[EMAIL]"
PHONE_PLACEHOLDER = "[PHONE]"
LINK_PLACEHOLDER = "[LINK]"

LINK_PATTERN = re.compile(
    r"(?:https?://|www\.)\S+|\b(?:linkedin|github|gitlab|xing)\.com/\S+", re.IGNORECASE,
)
EMAIL_PATTERN = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# A phone number starts with "+" or "0" and has digits with common separators.
PHONE_PATTERN = re.compile(r"(?<!\w)[+0]\d[\d\s().\-/]{5,}\d")
YEAR_PATTERN = re.compile(r"(?<!\d)(?:19|20)\d{2}(?!\d)")
MIN_PHONE_DIGITS = 8
MAX_PHONE_DIGITS = 15


@dataclass(frozen=True)
class MaskedCvText:
    text: str
    summary: MaskingSummary


def mask_personal_data(cv_text: str) -> MaskedCvText:
    # Links are replaced first, because a link can contain an e-mail address or digits.
    text_without_links, link_count = LINK_PATTERN.subn(LINK_PLACEHOLDER, cv_text)
    text_without_emails, email_count = EMAIL_PATTERN.subn(EMAIL_PLACEHOLDER, text_without_links)

    phone_count = 0

    def replace_phone_number(match: re.Match) -> str:
        nonlocal phone_count
        candidate = match.group()
        digit_count = sum(character.isdigit() for character in candidate)
        # A date range such as "01/2019 - 12/2021" looks like a phone number. Keep it,
        # because the dates show the work experience.
        looks_like_date_range = not candidate.startswith("+") and YEAR_PATTERN.search(candidate) is not None
        if not MIN_PHONE_DIGITS <= digit_count <= MAX_PHONE_DIGITS or looks_like_date_range:
            return candidate
        phone_count += 1
        return PHONE_PLACEHOLDER

    masked_text = PHONE_PATTERN.sub(replace_phone_number, text_without_emails)
    return MaskedCvText(
        text=masked_text,
        summary=MaskingSummary(emails=email_count, phone_numbers=phone_count, links=link_count),
    )

