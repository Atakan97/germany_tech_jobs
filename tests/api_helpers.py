import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import boto3
from moto import mock_aws

from job_analysis.service import JobAnalysisService
from models import Job
from storage import JobRepository


def valid_extraction():
    return json.dumps({
        "required_skills": [{"name": "Python", "evidence_line": 3, "evidence_quote": "Python is required."}],
        "preferred_skills": [], "skill_groups": [], "excluded_skills": [], "languages": [], "experience": None,
        "remote": {"mode": "unspecified", "locations": [], "evidence_line": None, "evidence_quote": None},
    })


class FakeClient:
    model = "@cf/openai/gpt-oss-120b"
    timeout = 60
    max_output_tokens = 2048

    def __init__(self, *responses):
        self.responses = iter(responses)
        self.calls = 0

    def extract(self, job, feedback, request_budget=None):
        if request_budget is not None:
            request_budget.reserve_request()
        self.calls += 1
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response, {"prompt_tokens": 100, "output_tokens": 80}


class DynamoDBTestCase(unittest.TestCase):
    def setUp(self):
        aws = mock_aws()
        aws.start()
        self.addCleanup(aws.stop)
        dynamodb = boto3.resource("dynamodb", region_name="eu-central-1",
                                  aws_access_key_id="testing", aws_secret_access_key="testing")
        dynamodb.create_table(
            TableName="test_jobs", KeySchema=[{"AttributeName": "dedupe_key", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "dedupe_key", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        self.repository = JobRepository(table_name="test_jobs", region_name="eu-central-1",
                                         aws_access_key_id="testing", aws_secret_access_key="testing")
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        self.cache_directory = Path(temporary_directory.name) / "cache"
        self.client = FakeClient(valid_extraction())
        self.service = JobAnalysisService(self.repository, self.client, self.cache_directory)

    def save_job(self, job_key="first", **changes):
        values = {
            "source": "test", "query": "python", "job_id": "test:" + job_key, "dedupe_key": job_key,
            "title": "Junior Developer", "company": "Example Company", "location": "Berlin",
            "remote_guess": False, "job_link": "https://example.com/jobs/" + job_key,
            "published_at": (datetime.now(timezone.utc)-timedelta(hours=1)).isoformat(),
            "description": "Python is required.", "salary_min": 60000.5,
        }
        values.update(changes)
        job = Job(**values)
        self.repository.save_jobs([job])
        return job
