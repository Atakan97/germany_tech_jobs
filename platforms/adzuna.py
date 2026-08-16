import time
import requests
from typing import List, Dict, Any
from models import Job
from platforms.base import BaseFetcher
from services.text_utils import build_job
import config


# Fetcher for Adzuna job search API
class AdzunaFetcher(BaseFetcher):
    name = "Adzuna"
    enabled = config.ENABLE_ADZUNA

    def _request(self, url: str, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        for attempt in range(1, 4):
            try:
                response = requests.get(url, params=params, timeout=30)

                if response.status_code == 403:
                    print("Adzuna 403: API key might be invalid or quota reached.")
                    return []

                if response.status_code == 429:
                    wait_time = 5 * attempt
                    print(f"Adzuna 429: Rate limited. Waiting for {wait_time}s...")
                    time.sleep(wait_time)
                    continue

                response.raise_for_status()
                data = response.json()
                return data.get("results", [])

            except requests.exceptions.JSONDecodeError:
                print("Adzuna JSON parse error.")
                time.sleep(2 * attempt)

            except Exception as e:
                print(f"Adzuna request error: {e}")
                time.sleep(2 * attempt)

        return []

    def fetch(self) -> List[Job]:
        records: List[Job] = []

        if not self.enabled:
            return records

        if not config.ADZUNA_APP_ID or not config.ADZUNA_APP_KEY:
            print("Adzuna keys not found, Adzuna skipped.")
            return records

        for query in config.SEARCH_QUERIES:
            print(f"Adzuna query: {query}")

            for page in range(1, config.MAX_PAGES_PER_QUERY + 1):
                params: Dict[str, Any] = {
                    "app_id": config.ADZUNA_APP_ID,
                    "app_key": config.ADZUNA_APP_KEY,
                    "what": query,
                    "where": config.WHERE,
                    "results_per_page": config.RESULTS_PER_PAGE,
                    "sort_by": "date",
                }

                if config.MAX_DAYS_OLD is not None:
                    params["max_days_old"] = config.MAX_DAYS_OLD

                url = config.ADZUNA_BASE_URL.format(page=page)
                results = self._request(url, params)

                if not results:
                    break

                for item in results:
                    title = item.get("title")
                    company = (item.get("company") or {}).get("display_name")
                    location = (item.get("location") or {}).get("display_name")
                    description = item.get("description")
                    link = item.get("redirect_url")
                    published_at = item.get("created")
                    category = (item.get("category") or {}).get("label")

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
                        salary_min=item.get("salary_min"),
                        salary_max=item.get("salary_max"),
                        salary_currency=item.get("salary_currency"),
                        contract_time=item.get("contract_time"),
                        category=category,
                    )
                    records.append(job)

                print(f"Adzuna query '{query}' page {page}: {len(results)} jobs")
                self.wait()

        return records
