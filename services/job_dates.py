"""Read source dates and apply the seven-day retention rule."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from email.utils import parsedate_to_datetime
import re

import config


def parse_publication_date(value) -> datetime:
    if isinstance(value, datetime):
        published = value
    elif type(value) in (int, float, Decimal):
        published = datetime.fromtimestamp(float(value), timezone.utc)
    elif isinstance(value, str) and value.strip():
        text = value.strip()
        if re.fullmatch(r"\d+(?:\.\d+)?", text):
            published = datetime.fromtimestamp(float(text), timezone.utc)
        elif re.match(r"(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\b", text, re.IGNORECASE):
            published = parsedate_to_datetime(text)
        else:
            published = datetime.fromisoformat(text.replace("Z", "+00:00"))
    else:
        raise ValueError("A valid publication date is required.")
    if published.tzinfo is None:
        published = published.replace(tzinfo=timezone.utc)
    return published.astimezone(timezone.utc)


def published_within_days(value, days=config.JOB_RETENTION_DAYS, now=None) -> bool:
    if days not in (1, 3, 7):
        raise ValueError("Choose a publication period of 1, 3 or 7 days.")
    # Undated postings cannot meet a publication-date filter.
    if value is None or value == "":
        return False
    current_time = datetime.now(timezone.utc) if now is None else now
    published = parse_publication_date(value)
    return current_time - timedelta(days=days) <= published <= current_time
