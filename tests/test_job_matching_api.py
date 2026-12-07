import importlib.util

if any(importlib.util.find_spec(name) is None for name in ("moto", "fastapi", "langgraph", "tiktoken")):
    import unittest
    raise unittest.SkipTest("Install requirements-api-test.txt to run the API tests.")

import uuid
from datetime import datetime, timedelta, timezone

import boto3
from fastapi.testclient import TestClient

from api.app import create_app
from create_profiles_table import create_profiles_table
from cv_profile.schemas import MaskingSummary
from cv_profile.service import calculate_expiry_timestamp
from storage import ProfileRepository
from tests.api_helpers import DynamoDBTestCase, FakeClient, valid_extraction
from tests.matching_helpers import make_profile

PROFILES_TABLE_NAME = "test_profiles"


class TestJobMatchingAPI(DynamoDBTestCase):
    def setUp(self):
        super().setUp()
        dynamodb_client = boto3.client(
            "dynamodb", region_name="eu-central-1",
            aws_access_key_id="testing", aws_secret_access_key="testing",
        )
        create_profiles_table(dynamodb_client, PROFILES_TABLE_NAME)
        self.profile_repository = ProfileRepository(
            table_name=PROFILES_TABLE_NAME, region_name="eu-central-1",
            aws_access_key_id="testing", aws_secret_access_key="testing",
        )

        # The fake model client has one answer, so only the first job gets an analysis.
        self.save_job("analyzed", title="Junior Developer", description="Python is required.")
        self.save_job("estimated", title="Junior Java Developer", description="Java and Spring Boot.")
        self.service.request_analysis("analyzed")
        self.service.process_pending()

        application = create_app(
            self.repository, self.client, [], profile_repository=self.profile_repository,
        )
        self.api = TestClient(application)
        self.addCleanup(self.api.close)

    def save_profile(self, status="confirmed") -> str:
        now = datetime.now(timezone.utc)
        profile_id = uuid.uuid4().hex
        self.profile_repository.save_new_profile({
            "profile_id": profile_id,
            "status": status,
            "created_at": now.isoformat(),
            "updated_at": now.isoformat(),
            "expires_at": calculate_expiry_timestamp(now),
            "profile_json": make_profile().model_dump_json(),
            "masking_json": MaskingSummary(emails=0, phone_numbers=0, links=0).model_dump_json(),
        })
        return profile_id

    def get_matches(self, profile_id, **parameters):
        return self.api.get(f"/profiles/{profile_id}/matches", params=parameters)

    def analyze_matches(self, profile_id, **parameters):
        return self.api.post(f"/profiles/{profile_id}/matches/analyze", params=parameters)

    def test_jobs_are_ranked_by_score_and_marked_as_estimated_or_analyzed(self):
        response = self.get_matches(self.save_profile())
        self.assertEqual(response.status_code, 200, response.text)
        page = response.json()
        self.assertEqual(page["total_count"], 2)
        self.assertIsNone(page["next_offset"])

        analyzed, estimated = page["items"]
        self.assertEqual(analyzed["job"]["dedupe_key"], "analyzed")
        self.assertEqual(analyzed["job"]["analysis_status"], "completed")
        self.assertEqual(analyzed["match"]["score"], 100)
        self.assertEqual(analyzed["match"]["label"], "strong")
        self.assertEqual(analyzed["match"]["score_kind"], "analyzed")
        self.assertEqual(analyzed["match"]["matched_skills"], ["Python"])

        self.assertEqual(estimated["job"]["dedupe_key"], "estimated")
        self.assertEqual(estimated["match"]["label"], "weak")
        self.assertEqual(estimated["match"]["score_kind"], "estimated")
        self.assertEqual(estimated["match"]["missing_skills"], ["Java", "Spring Boot"])

    def test_pages_use_an_offset(self):
        profile_id = self.save_profile()
        first_page = self.get_matches(profile_id, limit=1).json()
        self.assertEqual(first_page["next_offset"], 1)
        second_page = self.get_matches(profile_id, limit=1, offset=1).json()
        self.assertIsNone(second_page["next_offset"])
        self.assertEqual(second_page["items"][0]["job"]["dedupe_key"], "estimated")

    def test_the_publication_period_limits_the_jobs(self):
        old_date = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
        self.save_job("old", published_at=old_date)
        profile_id = self.save_profile()
        self.assertEqual(self.get_matches(profile_id, posted_within_days=7).json()["total_count"], 3)
        self.assertEqual(self.get_matches(profile_id, posted_within_days=1).json()["total_count"], 2)

    def test_a_draft_profile_cannot_be_matched_yet(self):
        response = self.get_matches(self.save_profile(status="draft"))
        self.assertEqual(response.status_code, 409)
        self.assertIn("Review and save your profile", response.json()["detail"])

    def test_an_unknown_or_malformed_profile_id(self):
        self.assertEqual(self.get_matches("f" * 32).status_code, 404)
        self.assertEqual(self.get_matches("not-an-id").status_code, 422)

    def test_invalid_parameters_return_422(self):
        profile_id = self.save_profile()
        for parameters in ({"posted_within_days": 5}, {"offset": -1}, {"limit": 0}):
            with self.subTest(parameters=parameters):
                self.assertEqual(self.get_matches(profile_id, **parameters).status_code, 422)

    def test_analyzing_top_matches_queues_unanalyzed_jobs_in_score_order(self):
        self.save_job("top-unanalyzed", title="Junior Python Developer",
                      description="Python is required.")
        profile_id = self.save_profile()

        first_call = self.analyze_matches(profile_id, max_analyses=2)
        self.assertEqual(first_call.status_code, 202, first_call.text)
        first_body = first_call.json()
        # Rank 1 ("analyzed") is already completed, Rank 2 ("top-unanalyzed") is queued,
        # and Rank 3 ("estimated") is outside the top 2.
        self.assertEqual(first_body["queued_count"], 1)
        self.assertEqual(first_body["pending_count"], 1)

        statuses = {item["job"]["dedupe_key"]: item["job"]["analysis_status"]
                    for item in first_body["items"]}
        self.assertEqual(statuses["analyzed"], "completed")
        self.assertEqual(statuses["top-unanalyzed"], "pending")
        self.assertEqual(statuses["estimated"], "not_requested")

        # Calling again while the top 2 are completed or pending does not queue lower-ranked jobs.
        second_call = self.analyze_matches(profile_id, max_analyses=2)
        self.assertEqual(second_call.status_code, 202)
        self.assertEqual(second_call.json()["queued_count"], 0)
        self.assertEqual(second_call.json()["pending_count"], 1)

        # Once the worker processes the queued job, its score changes from estimated to analyzed.
        self.service.client = FakeClient(valid_extraction())
        self.service.process_pending()
        updated = self.get_matches(profile_id).json()
        by_key = {item["job"]["dedupe_key"]: item for item in updated["items"]}
        self.assertEqual(by_key["top-unanalyzed"]["job"]["analysis_status"], "completed")
        self.assertEqual(by_key["top-unanalyzed"]["match"]["score_kind"], "analyzed")
        self.assertEqual(by_key["top-unanalyzed"]["match"]["score"], 100)


