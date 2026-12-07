import importlib.util
import json
import time
from unittest.mock import patch

if any(importlib.util.find_spec(name) is None for name in ("moto", "langgraph", "tiktoken")):
    import unittest
    raise unittest.SkipTest("Install requirements-api-test.txt to run the worker tests.")

from job_analysis.cloudflare_client import CloudflareError
from job_analysis.records import StoredAnalysis
from job_analysis.request_budget import RequestLimitReached
from job_analysis.service import JobAnalysisService, read_analysis
from tests.api_helpers import DynamoDBTestCase, FakeClient, valid_extraction


class TestAnalysisWorker(DynamoDBTestCase):
    def setUp(self):
        super().setUp()
        self.save_job()
        self.service.request_analysis("first")

    def test_groups_survive_storage_and_a_new_service_without_regeneration(self):
        self.save_job(description="Python is required. React or Vue is a plus.")
        extraction = json.loads(valid_extraction())
        extraction["skill_groups"] = [{
            "kind": "alternatives", "requirement": "preferred", "skills": ["React", "Vue"],
            "evidence_line": 4, "evidence_quote": "React or Vue is a plus.",
        }]
        client = FakeClient(json.dumps(extraction))
        service = JobAnalysisService(self.repository, client, self.cache_directory)
        service.request_analysis("first")
        self.assertEqual(service.process_pending()["completed"], 1)
        fresh_service = JobAnalysisService(self.repository, client, self.cache_directory)
        response = fresh_service.analysis_response(fresh_service.get_job("first"))
        self.assertEqual(response["status"], "completed")
        group = response["result"].analysis.skill_groups[0]
        self.assertEqual(group.skills, ["React", "Vue.js"])
        self.assertEqual(group.evidence, "React or Vue is a plus.")
        self.assertEqual(fresh_service.request_analysis("first")["status"], "completed")
        self.assertEqual(fresh_service.process_pending()["requests_used"], 0)
        self.assertEqual(client.calls, 1)

    def test_quota_stop_stays_pending_until_its_retry_time(self):
        retry_at = int(time.time()) + 120
        client = FakeClient(RequestLimitReached("Cloudflare rate limit reached.", retry_at=retry_at), valid_extraction())
        service = JobAnalysisService(self.repository, client, self.cache_directory)
        summary = service.process_pending()
        self.assertEqual(summary["deferred"], 1)
        self.assertEqual(summary["failed"], 0)
        response = service.analysis_response(service.get_job("first"))
        self.assertEqual(response["status"], "pending")
        self.assertIsNotNone(response["retry_at"])
        self.assertEqual(service.process_pending()["requests_used"], 0)
        self.assertEqual(client.calls, 1)
        with patch("job_analysis.service.time.time", return_value=retry_at + 2):
            self.assertEqual(service.process_pending()["completed"], 1)
        self.assertEqual(client.calls, 2)

    def test_failed_analysis_only_retries_when_explicitly_requested(self):
        client = FakeClient(CloudflareError("Cloudflare connection failed."), valid_extraction())
        service = JobAnalysisService(self.repository, client, self.cache_directory)
        self.assertEqual(service.process_pending()["failed"], 1)
        failed = service.request_analysis("first")
        self.assertEqual(failed["status"], "failed")
        self.assertEqual(failed["result"].errors, ["Cloudflare connection failed."])
        self.assertEqual(service.process_pending()["requests_used"], 0)
        self.assertEqual(service.request_analysis("first", retry_failed=True)["status"], "pending")
        self.assertEqual(service.process_pending()["completed"], 1)
        self.assertEqual(client.calls, 2)

    def test_process_interruption_recovers_after_the_worker_lease_expires(self):
        crashing = JobAnalysisService(self.repository, FakeClient(RuntimeError("test interruption")), self.cache_directory)
        with self.assertRaisesRegex(RuntimeError, "test interruption"):
            crashing.process_pending()
        record = read_analysis(self.repository.get_job("first"))
        self.assertEqual(record.status, "running")
        self.assertEqual(self.service.process_pending()["requests_used"], 0)
        with patch("job_analysis.service.time.time", return_value=record.lease_expires_at + 1):
            self.assertEqual(self.service.process_pending()["completed"], 1)
        self.assertEqual(read_analysis(self.repository.get_job("first")).status, "completed")

    def test_two_workers_cannot_claim_the_same_current_lease(self):
        now = int(time.time())
        job_item = self.repository.get_job("first")
        record = read_analysis(job_item)
        first = StoredAnalysis.model_validate({
            **record.model_dump(), "status": "running", "worker_id": "worker-one",
            "lease_expires_at": now + 600, "pending_reason": None,
        })
        second = StoredAnalysis.model_validate({**first.model_dump(), "worker_id": "worker-two"})
        self.assertTrue(self.service.analyses.claim(job_item, first, now))
        self.assertFalse(self.service.analyses.claim(job_item, second, now))

    def test_expired_worker_cannot_replace_a_new_workers_state(self):
        now = int(time.time())
        job_item = self.repository.get_job("first")
        record = read_analysis(job_item)
        first = StoredAnalysis.model_validate({
            **record.model_dump(), "status": "running", "worker_id": "old-worker",
            "lease_expires_at": now + 600, "pending_reason": None,
        })
        self.assertTrue(self.service.analyses.claim(job_item, first, now))
        second = StoredAnalysis.model_validate({**first.model_dump(), "worker_id": "new-worker", "lease_expires_at": now + 1201})
        self.assertTrue(self.service.analyses.claim(job_item, second, now + 601))
        pending = StoredAnalysis.model_validate({
            **first.model_dump(), "status": "pending", "worker_id": None, "lease_expires_at": 0,
            "pending_reason": "Old worker must not overwrite the new lease.",
        })
        self.assertFalse(self.service.analyses.finish("first", pending, "old-worker"))
        self.assertEqual(read_analysis(self.repository.get_job("first")).worker_id, "new-worker")

    def test_changed_source_does_not_call_the_model(self):
        self.save_job(description="Java is required.")
        summary = self.service.process_pending()
        self.assertEqual(summary["failed"], 1)
        self.assertEqual(self.client.calls, 0)
        self.assertEqual(self.service.analysis_response(self.service.get_job("first"))["status"], "outdated")

    def test_duplicate_inputs_on_different_jobs_share_the_completed_cache(self):
        self.save_job("second")
        self.service.request_analysis("second")
        summary = self.service.process_pending()
        self.assertEqual(summary["completed"], 2)
        self.assertEqual(summary["requests_used"], 1)
        self.assertEqual(self.client.calls, 1)

    def test_zero_request_pass_preserves_pending_work(self):
        summary = self.service.process_pending(max_requests=0)
        self.assertEqual(summary["deferred"], 1)
        self.assertEqual(summary["requests_used"], 0)
        self.assertEqual(self.client.calls, 0)
        self.assertEqual(read_analysis(self.repository.get_job("first")).status, "pending")

    def test_new_request_rejects_a_changed_existing_request_id(self):
        item = self.repository.get_job("first")
        record = read_analysis(item)
        replacement = StoredAnalysis.model_validate({**record.model_dump(), "id": "new-request"})
        self.assertTrue(self.service.analyses.enqueue(item, replacement, record.id))
        self.assertFalse(self.service.analyses.enqueue(item, record, record.id))
        self.assertEqual(read_analysis(self.repository.get_job("first")).id, "new-request")

    def test_job_changed_after_a_scan_is_not_processed_from_the_stale_scan(self):
        scanned_item = self.repository.get_job("first")
        self.save_job(description="Java is required.")
        with patch.object(self.service.analyses, "list_ready_page", return_value={"Items": [scanned_item]}):
            summary = self.service.process_pending()
        self.assertEqual(summary["skipped"], 1)
        self.assertEqual(self.client.calls, 0)
        self.assertEqual(read_analysis(self.repository.get_job("first")).status, "pending")

    def test_empty_filtered_scan_page_does_not_hide_pending_jobs_on_a_later_page(self):
        item = self.repository.get_job("first")
        with patch.object(self.service.analyses, "list_ready_page", side_effect=[
            {"Items": [], "LastEvaluatedKey": {"dedupe_key": "previous-page"}}, {"Items": [item]},
        ]) as scan:
            summary = self.service.process_pending()
        self.assertEqual(summary["completed"], 1)
        self.assertEqual(scan.call_args_list[1].args[1], {"dedupe_key": "previous-page"})
