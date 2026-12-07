"""Check source URLs without treating temporary failures as missing postings."""

from datetime import datetime, timedelta, timezone
import ipaddress
import socket
from urllib.parse import urljoin, urlparse

import requests


def validate_public_url(url):
    parsed = urlparse(url)
    if (parsed.scheme not in ("http", "https") or not parsed.hostname
            or parsed.username is not None or parsed.password is not None):
        raise ValueError("Source links must be public HTTP or HTTPS URLs without credentials.")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    if port not in (80, 443):
        raise ValueError("Source links must use a standard HTTP or HTTPS port.")
    addresses = socket.getaddrinfo(parsed.hostname, port, type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(address[4][0]).is_global for address in addresses):
        raise ValueError("Private and local network addresses cannot be checked.")


class SourceLinkChecker:
    def __init__(self, session=None):
        self.session = requests.Session() if session is None else session
        self.session.trust_env = False

    def read_status(self, url):
        current_url = url
        for redirect in range(6):
            validate_public_url(current_url)
            with self.session.get(
                current_url, timeout=(3, 10), allow_redirects=False, stream=True,
                headers={"User-Agent": "GermanyTechJobsCollector/1.0", "Accept": "text/html"},
            ) as response:
                status = response.status_code
                location = response.headers.get("Location")
            if status not in (301, 302, 303, 307, 308) or not location:
                return status
            current_url = urljoin(current_url, location)
        raise ValueError("The source link has too many redirects.")

    def check(self, url, now=None):
        current_time = datetime.now(timezone.utc) if now is None else now
        status = "check_failed"
        http_status = None
        error_type = None
        try:
            http_status = self.read_status(url)
            if http_status in (404, 410):
                status = "unavailable"
            elif 200 <= http_status < 300:
                status = "available"
        except (requests.RequestException, OSError, ValueError) as error:
            # Keep a failed-check state and schedule a later check. The posting is not marked missing.
            error_type = type(error).__name__
        interval = timedelta(minutes=30) if status == "check_failed" else timedelta(hours=6)
        return {"url": url, "status": status, "http_status": http_status,
                "checked_at": current_time.isoformat(), "next_check_at": int((current_time + interval).timestamp()),
                "error_type": error_type}
