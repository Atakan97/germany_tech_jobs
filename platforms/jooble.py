import time
import requests
from typing import List, Dict, Any
from models import Job
from platforms.base import BaseFetcher
from services.text_utils import build_job, clean_text
from services.job_dates import published_within_days
import config


class JoobleFetcher(BaseFetcher):
    name = "Jooble"
    enabled = config.ENABLE_JOOBLE

    # Send POST request to Jooble API
    def _request(self, url: str, payload: Dict[str, Any]) -> List[Dict[str, Any]]:
        for attempt in range(1, 4):
            try:
                response = requests.post(url, json=payload, timeout=30)

                if response.status_code in (401, 403):
                    print("Jooble 401/403: API key might be invalid or access denied.")
                    return []

                if response.status_code == 429:
                    wait_time = 5 * attempt
                    print(f"Jooble 429: Rate limited. Waiting for {wait_time}s...")
                    time.sleep(wait_time)
                    continue

                response.raise_for_status()
                data = response.json()
                return data.get("jobs", [])

            except requests.exceptions.JSONDecodeError:
                print("Jooble JSON parse error.")
                time.sleep(2 * attempt)

            except Exception as e:
                print(f"Jooble request error: {e}")
                time.sleep(2 * attempt)

        return []

    def fetch(self) -> List[Job]:
        records: List[Job] = []

        if not self.enabled:
            return records

        if not config.JOOBLE_API_KEY:
            print("Jooble API key not found, Jooble skipped.")
            return records

        url = config.JOOBLE_BASE_URL.format(key=config.JOOBLE_API_KEY)

        for query in config.SEARCH_QUERIES:
            print(f"Jooble query: {query}")

            for page in range(1, config.MAX_PAGES_PER_QUERY + 1):
                payload = {
                    "keywords": query,
                    "location": "Germany" if config.WHERE == "Deutschland" else config.WHERE,
                    "page": page,
                    "searchMode": 1,
                }

                jobs = self._request(url, payload)

                if not jobs:
                    break

                for item in jobs:
                    title = item.get("title") or item.get("position") or item.get("jobTitle")
                    company = item.get("company") or item.get("companyName") or item.get("employer")
                    location = item.get("location") or item.get("place") or item.get("city")
                    link = item.get("link") or item.get("url") or item.get("jobUrl")
                    published_at = (
                        item.get("updated")
                        or item.get("date")
                        or item.get("created")
                        or item.get("published")
                        or item.get("publicationDate")
                    )
                    description = (
                        item.get("snippet")
                        or item.get("description")
                        or item.get("jobDescription")
                        or item.get("content")
                    )
                    salary = item.get("salary")

                    if not published_within_days(published_at):
                        continue

                    job = build_job(
                        source=self.name,
                        query=query,
                        title=title,
                        company=company,
                        location=location,
                        remote=False,
                        job_link=link,
                        published_at=published_at,
                        description=description,
                        salary_min=None,
                        salary_max=None,
                        salary_currency=None,
                        contract_time=None,
                        category=clean_text(salary),
                    )
                    records.append(job)

                print(f"Jooble query '{query}' page {page}: {len(jobs)} jobs")
                self.wait()

        return records
