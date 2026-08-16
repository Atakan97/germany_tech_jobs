from typing import List
from models import Job
from platforms import (
    AdzunaFetcher,
    ArbeitnowFetcher,
    CareerjetFetcher,
    JoobleFetcher,
    RemoteOKFetcher,
)
from services import filter_and_score_records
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

    # Collect jobs from platforms
    raw_jobs = collect_jobs()
    print(f"\nTotal raw jobs collected: {len(raw_jobs)}")

    # Filter and score jobs
    filtered_jobs = filter_and_score_records(raw_jobs)

    if not filtered_jobs:
        print("\nNo jobs passed the filters.")
        print("Suggestions:")
        print("- Increase MAX_DAYS_OLD value in config.py.")
        print("- Expand TECH_KEYWORDS list in config.py.")
        print("- Set ENABLE_REMOTEOK to True in config.py.")
        return

    print(f"\nFiltered jobs passing criteria: {len(filtered_jobs)}")

    # Save to Amazon DynamoDB NoSQL
    print(f"Saving jobs to Amazon DynamoDB table...")
    repo = JobRepository()
    result = repo.save_jobs(filtered_jobs)

    print(f"Successfully processed {result.get('saved', 0)} of {len(filtered_jobs)} jobs to DynamoDB.")

    # Print preview of top jobs
    print("\nTop 10 highest matching jobs:")
    sorted_jobs = sorted(filtered_jobs, key=lambda j: j.match_score, reverse=True)[:10]
    for i, j in enumerate(sorted_jobs, 1):
        print(f"{i}. [{j.source}] {j.title} at {j.company} (Score: {j.match_score}) -> {j.job_link}")


if __name__ == "__main__":
    main()
