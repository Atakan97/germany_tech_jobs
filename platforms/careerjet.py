"""Collect current Careerjet v4 results with Publisher API authentication."""

import ipaddress
from urllib.parse import urlparse

import requests

import config
from platforms.base import BaseFetcher
from services.job_dates import published_within_days
from services.text_utils import build_job


class CareerjetError(RuntimeError):
    pass


class CareerjetFetcher(BaseFetcher):
    name = "Careerjet"
    enabled = config.ENABLE_CAREERJET

    def validate_configuration(self):
        if not config.CAREERJET_API_KEY:
            raise CareerjetError("Set CAREERJET_API_KEY to the current Publisher API key.")
        referer = urlparse(config.CAREERJET_REFERER)
        if referer.scheme not in ("http", "https") or not referer.hostname:
            raise CareerjetError("Set CAREERJET_REFERER to the website registered in your Publisher account.")
        if not config.CAREERJET_USER_IP:
            raise CareerjetError("Set CAREERJET_USER_IP to the real public IP used for the query.")
        if not ipaddress.ip_address(config.CAREERJET_USER_IP).is_global:
            raise CareerjetError("CAREERJET_USER_IP must be a public IP address.")

    def _request(self, parameters):
        response = requests.get(
            config.CAREERJET_BASE_URL, params=parameters,
            auth=(config.CAREERJET_API_KEY, ""),
            headers={"Accept": "application/json", "Referer": config.CAREERJET_REFERER,
                     "User-Agent": config.CAREERJET_USER_AGENT},
            timeout=(5, 30), allow_redirects=False,
        )
        if response.status_code != 200:
            raise CareerjetError(
                f"Careerjet returned HTTP {response.status_code}. Check the Publisher key, "
                "registered website and public IP before retrying."
            )
        data = response.json()
        if not isinstance(data, dict) or data.get("type") != "JOBS" or not isinstance(data.get("jobs"), list):
            raise CareerjetError("Careerjet did not return a JOBS response with a jobs list.")
        return data

    def fetch(self):
        records = []
        if not self.enabled:
            return records
        self.validate_configuration()
        for query in config.SEARCH_QUERIES:
            for page in range(1, config.MAX_PAGES_PER_QUERY + 1):
                parameters = {
                    "keywords": query,
                    "location": "Germany" if config.WHERE == "Deutschland" else config.WHERE,
                    "locale_code": "de_DE", "page_size": config.CAREERJET_PAGESIZE,
                    "page": page, "sort": "date", "fragment_size": 10000,
                    "user_ip": config.CAREERJET_USER_IP, "user_agent": config.CAREERJET_USER_AGENT,
                }
                data = self._request(parameters)
                jobs = data["jobs"]
                for item in jobs:
                    if not published_within_days(item.get("date")):
                        continue
                    records.append(build_job(
                        source=self.name, query=query, title=item["title"],
                        company=item.get("company"), location=item.get("locations"),
                        remote=False, job_link=item["url"], published_at=item["date"],
                        description=item.get("description"),
                        salary_min=item.get("salary_min"), salary_max=item.get("salary_max"),
                        salary_currency=item.get("salary_currency_code"),
                    ))
                print(f"Careerjet query '{query}' page {page}: {len(jobs)} jobs")
                if not jobs or page >= data["pages"]:
                    break
                self.wait()
        return records
