"""Process analysis requests saved by the API in the existing DynamoDB table."""

import argparse
import json
import sys
import time

from api.settings import create_server_client
from job_analysis.service import JobAnalysisService
from storage import JobRepository
from services.job_maintenance import maintain_jobs


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=5, help="Maximum ready jobs in one pass (1 to 50)")
    parser.add_argument("--max-requests", type=int, default=10, help="Generation attempts per pass")
    parser.add_argument("--watch", action="store_true", help="Keep checking for newly queued jobs")
    parser.add_argument("--poll-seconds", type=int, default=30, help="Delay between watch passes (15 to 60)")
    arguments = parser.parse_args(argv)
    if not 1 <= arguments.limit <= 50 or arguments.max_requests < 0:
        parser.error("--limit must be 1 to 50 and --max-requests cannot be negative")
    if not 15 <= arguments.poll_seconds <= 60:
        parser.error("--poll-seconds must be between 15 and 60")
    client = create_server_client()
    if arguments.max_requests:
        client.require_credentials()
    repository = JobRepository()
    service = JobAnalysisService(repository, client)
    next_maintenance = 0
    while True:
        if arguments.watch and time.monotonic() >= next_maintenance:
            print(json.dumps({"maintenance": maintain_jobs(repository, link_limit=10)}), flush=True)
            next_maintenance = time.monotonic() + 900
        summary = service.process_pending(arguments.limit, arguments.max_requests)
        print(json.dumps(summary), flush=True)
        if not arguments.watch:
            if summary["deferred"]:
                return 3
            return 1 if summary["failed"] else 0
        time.sleep(arguments.poll_seconds)


if __name__ == "__main__":
    sys.exit(main())
