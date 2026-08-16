from main import collect_jobs
from services import filter_and_score_records
from storage import JobRepository


# AWS Lambda entry point for serverless scheduled runs
def lambda_handler(event, context):
    print("Starting Job Collector inside AWS Lambda...")

    raw_jobs = collect_jobs()
    print(f"Total raw jobs collected: {len(raw_jobs)}")

    filtered_jobs = filter_and_score_records(raw_jobs)
    print(f"Filtered jobs ready for DynamoDB: {len(filtered_jobs)}")

    if not filtered_jobs:
        return {
            "statusCode": 200,
            "body": {
                "message": "No jobs passed the filter criteria.",
                "raw_count": len(raw_jobs),
                "saved_count": 0,
            }
        }

    repo = JobRepository()
    result = repo.save_jobs(filtered_jobs)

    return {
        "statusCode": 200,
        "body": {
            "message": "Job collector pipeline executed successfully.",
            "raw_count": len(raw_jobs),
            "filtered_count": len(filtered_jobs),
            "saved_to_dynamodb": result.get("saved", 0),
        }
    }
