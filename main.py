from typing import List
from models import Job
from platforms import (
    AdzunaFetcher,
    ArbeitnowFetcher,
    CareerjetFetcher,
    JoobleFetcher,
    RemoteOKFetcher,
)
from services import filter_job_records
from services.job_dates import parse_publication_date
from storage import JobRepository


def collect_jobs() -> List[Job]:
    fetchers = [
        AdzunaFetcher(),
        ArbeitnowFetcher(),
        RemoteOKFetcher(),
        JoobleFetcher(),
        CareerjetFetcher(),
    ]

    all_jobs: List[Job] = []

    for fetcher in fetchers:
        if fetcher.enabled:
            print(f"\n--- Fetching from {fetcher.name} ---")
            platform_jobs = fetcher.fetch()
            all_jobs.extend(platform_jobs)
        else:
            print(f"Skipping {fetcher.name} (disabled in config).")

    return all_jobs


def main():
    print("Starting Germany Tech Jobs Collector...")
    repo = JobRepository()
    print(f"Retention cleanup: {repo.delete_expired_jobs()}")

    # Collect jobs from platforms
    raw_jobs = collect_jobs()
    print(f"\nTotal raw jobs collected: {len(raw_jobs)}")

    # Filter jobs
    filtered_jobs = filter_job_records(raw_jobs)

    if not filtered_jobs:
        print("\nNo jobs passed the filters.")
        print("Suggestions:")
        print("- Check whether the sources have postings from the last seven days.")
        print("- Expand TECH_KEYWORDS list in config.py.")
        print("- Set ENABLE_REMOTEOK to True in config.py.")
        return

    print(f"\nFiltered jobs passing criteria: {len(filtered_jobs)}")

    # Save to Amazon DynamoDB NoSQL
    print(f"Saving jobs to Amazon DynamoDB table...")
    result = repo.save_jobs(filtered_jobs)

    print(f"Successfully processed {result.get('saved', 0)} of {len(filtered_jobs)} jobs to DynamoDB.")

    # Print preview of the newest jobs
    print("\nNewest 10 jobs:")
    newest_jobs = sorted(filtered_jobs, key=lambda job: parse_publication_date(job.published_at),
                         reverse=True)[:10]
    for position, job in enumerate(newest_jobs, 1):
        print(f"{position}. [{job.source}] {job.title} at {job.company} -> {job.job_link}")


if __name__ == "__main__":
    main()
