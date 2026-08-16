import requests
from datetime import datetime, timezone
from typing import List, Optional
from models import Job
from platforms.base import BaseFetcher
from services.text_utils import build_job
import config


# Fetcher for RemoteOK public API
class RemoteOKFetcher(BaseFetcher):
    name = "RemoteOK"
    enabled = config.ENABLE_REMOTEOK

    # Check if location is in Germany or allowed worldwide
    def _is_location_ok(self, location: Optional[str]) -> bool:
        if config.INCLUDE_REMOTE_WORLDWIDE:
            return True

        loc = (location or "").lower()
        return any(keyword in loc for keyword in config.COUNTRY_KEYWORDS)

    def fetch(self) -> List[Job]:
        records: List[Job] = []

        if not self.enabled:
            return records

        headers = {
            "User-Agent": "Mozilla/5.0 (compatible; PersonalJobAggregator/1.0)"
        }

        try:
            response = requests.get(config.REMOTEOK_BASE_URL, headers=headers, timeout=30)
            response.raise_for_status()
            data = response.json()

        except Exception as e:
            print(f"RemoteOK error: {e}")
            return records

        for item in data:
            if not isinstance(item, dict):
                continue

            if "position" not in item and "title" not in item:
                continue

            title = item.get("position") or item.get("title")
            company = item.get("company")
            location = item.get("location") or "Remote"
            description = item.get("description") or item.get("original") or ""
            tags = item.get("tags") or []

            if isinstance(tags, list):
                tags_text = " ".join(str(t) for t in tags)
            else:
                tags_text = str(tags)

            search_text = f"{title} {company} {location} {description} {tags_text}".lower()

            if not any(k.lower() in search_text for k in config.TECH_KEYWORDS):
                continue

            if not self._is_location_ok(location):
                continue

            link = item.get("url") or item.get("original_url")
            if not link and item.get("id"):
                link = f"https://remoteok.com/remote-jobs/{item.get('id')}"

            published_at = item.get("date")
            if published_at is None and item.get("epoch"):
                try:
                    published_at = datetime.fromtimestamp(int(item.get("epoch")), tz=timezone.utc).isoformat()
                except Exception:
                    published_at = None

            job = build_job(
                source=self.name,
                query="remoteok",
                title=title,
                company=company,
                location=location,
                remote=True,
                job_link=link,
                published_at=published_at,
                description=description,
                salary_min=None,
                salary_max=None,
                salary_currency=None,
                contract_time=None,
                category=tags_text,
            )
            records.append(job)

        print(f"RemoteOK: {len(records)} jobs")
        return records
