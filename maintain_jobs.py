"""Delete postings older than seven days and check due source links."""

import argparse
import json
import time

from services.job_maintenance import maintain_jobs
from storage import JobRepository


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Count expired records without changing them")
    parser.add_argument("--link-limit", type=int, default=20, help="Maximum source-link checks in one pass")
    parser.add_argument("--watch", action="store_true", help="Repeat maintenance while this process runs")
    parser.add_argument("--poll-seconds", type=int, default=900, help="Seconds between passes (60 to 3600)")
    arguments = parser.parse_args()
    if not 0 <= arguments.link_limit <= 100 or not 60 <= arguments.poll_seconds <= 3600:
        parser.error("--link-limit must be 0 to 100 and --poll-seconds must be 60 to 3600")
    repository = JobRepository()
    while True:
        print(json.dumps(maintain_jobs(repository, arguments.link_limit, arguments.dry_run)), flush=True)
        if not arguments.watch:
            return
        time.sleep(arguments.poll_seconds)


if __name__ == "__main__":
    main()
