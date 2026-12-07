import importlib.util
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

if any(importlib.util.find_spec(name) is None for name in ("moto", "fastapi", "langgraph", "tiktoken")):
    import unittest
    raise unittest.SkipTest("Install requirements-api-test.txt to run the API tests.")

from botocore.exceptions import ClientError
from fastapi.testclient import TestClient

from api.app import create_app, encode_cursor
from tests.api_helpers import DynamoDBTestCase, FakeClient, valid_extraction


class TestJobsAPI(DynamoDBTestCase):
    def setUp(self):
        super().setUp()
        self.save_job()
        self.api = TestClient(create_app(self.repository, self.client, ["http://localhost:5173"]))
        self.addCleanup(self.api.close)

    def test_health_and_openapi_do_not_need_aws_or_cloudflare(self):
        api = TestClient(create_app(origins=[]))
        self.addCleanup(api.close)
        with patch("api.app.JobRepository", side_effect=AssertionError("No AWS for health or docs")):
            self.assertEqual(api.get("/health").json(), {"status": "ok"})
            schema = api.get("/openapi.json").json()
        self.assertIn("/jobs/{job_key}/analysis", schema["paths"])
        self.assertIn("AnalysisResponse", schema["components"]["schemas"])

    def test_list_returns_summaries_with_a_working_next_cursor(self):
        self.save_job("second")
        first_page = self.api.get("/jobs", params={"limit": 1})
        self.assertEqual(first_page.status_code, 200)
        first_data = first_page.json()
        self.assertEqual(len(first_data["items"]), 1)
        self.assertNotIn("description", first_data["items"][0])
        second_data = self.api.get("/jobs", params={"limit": 1, "cursor": first_data["next_cursor"]}).json()
        keys = {first_data["items"][0]["dedupe_key"], second_data["items"][0]["dedupe_key"]}
        self.assertEqual(keys, {"first", "second"})
        self.assertIsNone(second_data["next_cursor"])

    def test_detail_serializes_decimal_salary_and_hides_internal_analysis_data(self):
        self.api.post("/jobs/first/analysis")
        response = self.api.get("/jobs/first")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["salary_min"], 60000.5)
        self.assertEqual(response.json()["description"], "Python is required.")
        self.assertEqual(response.json()["analysis_status"], "pending")
        self.assertNotIn("job_analysis", response.json())
        self.assertNotIn("settings", response.json())

    def test_legacy_unix_publication_dates_work_in_lists_and_details(self):
        published = int((datetime.now(timezone.utc)-timedelta(hours=2)).timestamp())
        self.repository.table.update_item(Key={"dedupe_key":"first"}, UpdateExpression="SET published_at = :date",
                                          ExpressionAttributeValues={":date":published})
        page_response = self.api.get("/jobs")
        detail_response = self.api.get("/jobs/first")
        self.assertEqual(page_response.status_code, 200)
        self.assertEqual(detail_response.status_code, 200)
        expected_date = datetime.fromtimestamp(published, timezone.utc).isoformat()
        self.assertEqual(page_response.json()["items"][0]["published_at"], expected_date)
        self.assertEqual(detail_response.json()["published_at"], expected_date)
        self.assertEqual(self.repository.get_job("first")["published_at"], published)

    def test_publication_period_filters_all_stored_pages(self):
        for key, days in [("two-days",2),("five-days",5),("old",8)]:
            self.save_job(key)
            self.repository.table.update_item(Key={"dedupe_key":key}, UpdateExpression="SET published_at = :date",
                ExpressionAttributeValues={":date":(datetime.now(timezone.utc)-timedelta(days=days)).isoformat()})
        expected = {1:{"first"}, 3:{"first","two-days"}, 7:{"first","two-days","five-days"}}
        for days in (1,3,7):
            keys = set()
            cursor = None
            while True:
                parameters = {"limit":1,"posted_within_days":days}
                if cursor is not None:
                    parameters["cursor"] = cursor
                response = self.api.get("/jobs", params=parameters)
                self.assertEqual(response.status_code, 200)
                page = response.json()
                keys.update(item["dedupe_key"] for item in page["items"])
                cursor = page["next_cursor"]
                if cursor is None:
                    break
            self.assertEqual(keys, expected[days])

    def test_expired_postings_are_not_opened_or_queued_for_analysis(self):
        self.repository.table.update_item(Key={"dedupe_key":"first"}, UpdateExpression="SET published_at = :date",
            ExpressionAttributeValues={":date":(datetime.now(timezone.utc)-timedelta(days=8)).isoformat()})
        for method, path in [("get","/jobs/first"),("get","/jobs/first/analysis"),("post","/jobs/first/analysis")]:
            with self.subTest(path=path,method=method):
                self.assertEqual(self.api.request(method,path).status_code,404)
        self.assertEqual(self.api.get("/jobs").json()["items"], [])
        self.assertEqual(self.client.calls, 0)

    def test_source_link_status_is_tied_to_the_checked_url(self):
        item = self.repository.get_job("first")
        self.repository.save_source_link_check(item, {"url":item["job_link"],"status":"unavailable",
            "checked_at":datetime.now(timezone.utc).isoformat(),"http_status":404,"next_check_at":0})
        response = self.api.get("/jobs/first").json()
        self.assertEqual(response["source_link_status"],"unavailable")
        self.assertIsNotNone(response["source_link_checked_at"])
        self.assertNotIn("source_link_check",response)
        self.repository.table.update_item(Key={"dedupe_key":"first"}, UpdateExpression="SET job_link = :url",
            ExpressionAttributeValues={":url":"https://example.com/new"})
        response = self.api.get("/jobs/first").json()
        self.assertEqual(response["source_link_status"],"unchecked")
        self.assertIsNone(response["source_link_checked_at"])

    def test_missing_job_is_404_for_every_job_route(self):
        for method, path in [("get", "/jobs/missing"), ("get", "/jobs/missing/analysis"),
                             ("post", "/jobs/missing/analysis")]:
            with self.subTest(method=method, path=path):
                self.assertEqual(self.api.request(method, path).status_code, 404)

    def test_invalid_pagination_is_rejected_before_a_scan(self):
        for params in [{"limit": 0}, {"limit": 101}, {"posted_within_days":2},
                       {"posted_within_days":8}, {"cursor": "not base64!"},
                       {"cursor": encode_cursor({"wrong_key": "first"})}]:
            with self.subTest(params=params), patch.object(self.repository, "list_jobs_page") as scan:
                self.assertEqual(self.api.get("/jobs", params=params).status_code, 422)
                scan.assert_not_called()

    def test_allowed_origin_gets_cors_headers_and_other_origins_are_rejected(self):
        headers = {"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"}
        allowed = self.api.options("/jobs/first/analysis", headers=headers)
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(allowed.headers["access-control-allow-origin"], "http://localhost:5173")
        headers["Origin"] = "https://example.org"
        rejected = self.api.options("/jobs/first/analysis", headers=headers)
        self.assertEqual(rejected.status_code, 400)
        self.assertNotIn("access-control-allow-origin", rejected.headers)

    def test_repeated_post_keeps_one_pending_request_without_calling_the_model(self):
        first = self.api.post("/jobs/first/analysis")
        saved = self.repository.get_job("first")["job_analysis"]
        second = self.api.post("/jobs/first/analysis")
        self.assertEqual(first.status_code, 202)
        self.assertEqual(first.json(), second.json())
        self.assertEqual(saved["id"], self.repository.get_job("first")["job_analysis"]["id"])
        self.assertEqual(self.client.calls, 0)

    def test_worker_persists_a_result_that_a_new_api_instance_can_read(self):
        self.api.post("/jobs/first/analysis")
        summary = self.service.process_pending()
        self.assertEqual(summary["completed"], 1)
        restarted = TestClient(create_app(self.repository, FakeClient(), []))
        self.addCleanup(restarted.close)
        response = restarted.get("/jobs/first/analysis").json()
        self.assertEqual(response["status"], "completed")
        self.assertEqual(response["result"]["analysis"]["required_skills"][0]["name"], "Python")
        self.assertEqual(response["result"]["analysis"]["required_skills"][0]["evidence"], "Python is required.")
        self.assertEqual(restarted.get("/jobs").json()["items"][0]["analysis_status"], "completed")
        reused = restarted.post("/jobs/first/analysis")
        self.assertEqual(reused.status_code, 200)
        self.assertEqual(reused.json()["result"], response["result"])
        self.assertEqual(self.client.calls, 1)

    def test_job_refresh_preserves_analysis_and_first_seen_but_exposes_outdated_results(self):
        self.api.post("/jobs/first/analysis")
        self.service.process_pending()
        before = self.repository.get_job("first")
        self.save_job(description="Java is required.", salary_min=None)
        after = self.repository.get_job("first")
        self.assertEqual(after["job_analysis"], before["job_analysis"])
        self.assertEqual(after["first_seen_at"], before["first_seen_at"])
        self.assertNotIn("salary_min", after)
        stale = self.api.get("/jobs/first/analysis").json()
        self.assertEqual(stale["status"], "outdated")
        self.assertIsNone(stale["result"])
        self.assertEqual(self.api.post("/jobs/first/analysis").status_code, 202)
        self.assertNotEqual(after["job_analysis"]["id"], self.repository.get_job("first")["job_analysis"]["id"])

    def test_a_posting_too_long_for_analysis_is_not_silently_shortened(self):
        self.save_job(description="x" * 8001)
        response = self.api.post("/jobs/first/analysis")
        self.assertEqual(response.status_code, 422)
        self.assertIn("description", response.json()["detail"])
        self.assertNotIn("job_analysis", self.repository.get_job("first"))

    def test_storage_error_is_503_instead_of_a_missing_job_or_empty_list(self):
        error = ClientError({"Error": {"Code": "AccessDeniedException", "Message": "test denied"}}, "GetItem")
        with patch.object(self.repository, "get_job", side_effect=error):
            self.assertEqual(self.api.get("/jobs/first").status_code, 503)
        with patch.object(self.repository, "list_jobs_page", side_effect=error):
            response = self.api.get("/jobs")
        self.assertEqual(response.status_code, 503)
        self.assertIn("DynamoDB", response.json()["detail"])

    def test_changed_job_during_enqueue_returns_conflict_without_saving_a_stale_request(self):
        real_enqueue = self.service.analyses.enqueue

        def change_before_enqueue(job_item, record, previous_id):
            self.save_job(description="Java is required.")
            return real_enqueue(job_item, record, previous_id)

        with patch("storage.analysis_repository.AnalysisRepository.enqueue", side_effect=change_before_enqueue):
            response = self.api.post("/jobs/first/analysis")
        self.assertEqual(response.status_code, 409)
        self.assertNotIn("job_analysis", self.repository.get_job("first"))
