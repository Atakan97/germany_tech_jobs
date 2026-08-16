import time
import requests
from typing import List, Dict, Any, Union
from models import Job
from platforms.base import BaseFetcher
from services.text_utils import build_job, clean_text, published_within_max_days
import config


# Fetcher for Careerjet search API
class CareerjetFetcher(BaseFetcher):
    name = "Careerjet"
    enabled = config.ENABLE_CAREERJET

    def _to_text(self, value: Union[None, str, list, dict]) -> str:
        if value is None:
            return ""

        if isinstance(value, list):
            return ", ".join(str(v) for v in value)

        if isinstance(value, dict):
            return str(
                value.get("display_name")
                or value.get("name")
                or value.get("#text")
                or value.get("value")
                or ""
            )

        return str(value)

    def _extract_jobs(self, data: Any) -> List[Dict[str, Any]]:
        if isinstance(data, list):
            return data

        if not isinstance(data, dict):
            return []

        for root_key in ["careerjet", "response", "result", "results"]:
            if root_key in data and isinstance(data[root_key], dict):
                return self._extract_jobs(data[root_key])

        jobs = (
            data.get("jobs")
            or data.get("job")
            or data.get("results")
            or data.get("result")
            or data.get("offers")
            or data.get("offer")
        )

        if isinstance(jobs, dict):
            job_list = (
                jobs.get("job")
                or jobs.get("jobs")
                or jobs.get("item")
                or jobs.get("offer")
            )

            if isinstance(job_list, list):
                return job_list

            if isinstance(job_list, dict):
                return [job_list]

        if isinstance(jobs, list):
            return jobs

        return []

    # Send GET request to Careerjet API
    def _request(self, params: Dict[str, Any]) -> Dict[str, Any]:
        headers = {
            "Accept": "application/json",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
            "Referer": "http://localhost",
        }

        for attempt in range(1, 4):
            try:
                response = requests.get(
                    config.CAREERJET_BASE_URL,
                    params=params,
                    headers=headers,
                    timeout=30,
                )

                if response.status_code in (401, 403):
                    print("Careerjet 401/403: API key might be invalid or access denied.")
                    return {}

                if response.status_code == 429:
                    wait_time = 5 * attempt
                    print(f"Careerjet 429: Rate limited. Waiting for {wait_time}s...")
                    time.sleep(wait_time)
                    continue

                response.raise_for_status()

                try:
                    return response.json()
                except Exception:
                    try:
                        import xmltodict
                        return xmltodict.parse(response.content)
                    except Exception:
                        print("Careerjet response could not be parsed.")
                        return {}

            except requests.exceptions.JSONDecodeError:
                print("Careerjet JSON parse error.")
                time.sleep(2 * attempt)

            except Exception as e:
                print(f"Careerjet request error: {e}")
                time.sleep(2 * attempt)

        return {}

    def fetch(self) -> List[Job]:
        records: List[Job] = []

        if not self.enabled:
            return records

        if not config.CAREERJET_API_KEY:
            print("Careerjet API key not found, Careerjet skipped.")
            return records

        for query in config.SEARCH_QUERIES:
            print(f"Careerjet query: {query}")

            for page in range(1, config.MAX_PAGES_PER_QUERY + 1):
                params = {
                    "affiliateid": config.CAREERJET_API_KEY,
                    "keywords": query,
                    "location": "Germany" if config.WHERE == "Deutschland" else config.WHERE,
                    "pagesize": config.CAREERJET_PAGESIZE,
                    "page": page,
                    "sort": "d",
                    "user_ip": "127.0.0.1",
                    "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                    "locale_code": "de_DE",
                }

                data = self._request(params)
                jobs = self._extract_jobs(data)

                if not jobs:
                    break

                for item in jobs:
                    title = self._to_text(item.get("title") or item.get("position") or item.get("job_title"))
                    company = self._to_text(item.get("company") or item.get("company_name") or item.get("employer"))
                    location = self._to_text(item.get("locations") or item.get("location") or item.get("place") or item.get("city"))
                    link = self._to_text(item.get("url") or item.get("link") or item.get("redirect_url") or item.get("job_url"))
                    published_at = self._to_text(item.get("date") or item.get("published") or item.get("created") or item.get("publication_date")) or None
                    description = self._to_text(item.get("description") or item.get("snippet") or item.get("content") or item.get("job_description"))
                    salary = self._to_text(item.get("salary") or item.get("salary_min") or item.get("salary_max"))

                    if not published_within_max_days(published_at):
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

                print(f"Careerjet query '{query}' page {page}: {len(jobs)} jobs")
                self.wait()

        return records
