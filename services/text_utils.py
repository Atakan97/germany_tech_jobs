import re
import html
import hashlib
from typing import Optional
from models import Job
from services.description_text import clean_description
import config
from services.job_dates import parse_publication_date

# Clean text by removing HTML tags, script blocks and extra spaces
def clean_text(value: Optional[str]) -> str:
    if value is None:
        return ""
    text = str(value)
    text = re.sub(r"<script.*?>.*?</script>", " ", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<style.*?>.*?</style>", " ", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text

# Create a unique hash key to detect duplicate jobs
def make_dedupe_key(title: str, company: str, location: str) -> str:
    clean_t = clean_text(title).lower()
    clean_c = clean_text(company).lower()
    clean_l = clean_text(location).lower()
    raw = f"{clean_t}|{clean_c}|{clean_l}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]

# Create a unique job ID based on source and URL, or alternative to title and company
def make_job_id(source: str, url: Optional[str], title: str, company: str) -> str:
    src = source.lower()
    if url:
        raw = url.lower().strip()
        return f"{src}:{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:20]}"

    return f"{src}:{make_dedupe_key(title, company, '')}"

# Check if the text or location contains remote work keywords
def remote_guess(text: str, location: str = "") -> bool:
    combined = f"{text} {location}".lower()
    keywords = ["remote", "home office", "wfh", "work from home"]
    for kw in keywords:
        if kw in combined:
            return True
    return False

def build_job(
    source: str,
    query: str,
    title: Optional[str],
    company: Optional[str],
    location: Optional[str],
    remote: bool,
    job_link: Optional[str],
    published_at: Optional[str],
    description: Optional[str],
    salary_min: Optional[float] = None,
    salary_max: Optional[float] = None,
    salary_currency: Optional[str] = None,
    contract_time: Optional[str] = None,
    category: Optional[str] = None,
) -> Job:
    cleaned_title = clean_text(title)
    cleaned_company = clean_text(company)
    cleaned_location = clean_text(location)
    cleaned_description = clean_description(description) if description is not None else ""
    cleaned_category = clean_text(category)

    full_text = f"{cleaned_title} {cleaned_description}".lower()
    is_remote = bool(remote or remote_guess(full_text, cleaned_location))

    return Job(
        source=source,
        query=query,
        job_id=make_job_id(source, job_link, cleaned_title, cleaned_company),
        dedupe_key=make_dedupe_key(cleaned_title, cleaned_company, cleaned_location),
        title=cleaned_title,
        company=cleaned_company,
        location=cleaned_location,
        remote_guess=is_remote,
        job_link=job_link or "",
        published_at=parse_publication_date(published_at).isoformat() if published_at is not None else None,
        description=cleaned_description,
        salary_min=salary_min,
        salary_max=salary_max,
        salary_currency=salary_currency,
        contract_time=contract_time,
        category=cleaned_category,
    )
