import requests
from typing import List, Optional
from models import Job
from platforms.base import BaseFetcher
from services.text_utils import build_job
import config


# Fetcher for Arbeitnow job board API
class ArbeitnowFetcher(BaseFetcher):
    name = "Arbeitnow"
    enabled = config.ENABLE_ARBEITNOW

    # Check if the job location is within Germany or allowed remote
    def _is_country_ok(self, location: Optional[str], remote: bool) -> bool:
        loc = (location or "").lower()

        if any(keyword in loc for keyword in config.COUNTRY_KEYWORDS):
            return True

        if remote and any(keyword in loc for keyword in config.COUNTRY_KEYWORDS):
            return True

        if config.INCLUDE_REMOTE_WORLDWIDE and remote:
            return True

        return False

    def fetch(self) -> List[Job]:
        records: List[Job] = []

        if not self.enabled:
            return records

        for page in range(1, config.ARBEITNOW_MAX_PAGES + 1):
            try:
                response = requests.get(
                    config.ARBEITNOW_BASE_URL,
                    params={"page": page},
                    timeout=30
                )
                response.raise_for_status()
                data = response.json()
                jobs = data.get("data", [])

            except Exception as e:
                print(f"Arbeitnow page {page} error: {e}")
                break

            if not jobs:
                break

            for item in jobs:
                title = item.get("title")
                company = item.get("company_name")
                location = item.get("location")
                description = item.get("description")
                remote = bool(item.get("remote", False))
                link = item.get("url")

                if not link and item.get("slug"):
                    link = f"https://www.arbeitnow.com/view/{item.get('slug')}"

                published_at = item.get("created_at")
                tags = item.get("tags") or []
                job_types = item.get("job_types") or []

                tags_text = " ".join(str(t) for t in tags)
                job_types_text = " ".join(str(t) for t in job_types)

                search_text = f"{title} {company} {location} {description} {tags_text} {job_types_text}".lower()

                if not any(k.lower() in search_text for k in config.TECH_KEYWORDS):
                    continue

                if not self._is_country_ok(location, remote):
                    continue

                job = build_job(
                    source=self.name,
                    query="arbeitnow",
                    title=title,
                    company=company,
                    location=location,
                    remote=remote,
                    job_link=link,
                    published_at=published_at,
                    description=description,
                    salary_min=None,
                    salary_max=None,
                    salary_currency=None,
                    contract_time=job_types_text,
                    category=tags_text,
                )
                records.append(job)

            print(f"Arbeitnow page {page}: {len(jobs)} jobs")
            self.wait()

        return records
