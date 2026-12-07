import importlib.util
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

if importlib.util.find_spec("langgraph") is None:
    raise unittest.SkipTest("Install requirements-agent.txt to run the optional analyzer tests.")

from pydantic import ValidationError

from analyze_jobs import main
from job_analysis.batch import analyze_jobs
from job_analysis.cloudflare_client import CloudflareError
from job_analysis.request_budget import RequestBudget, RequestLimitReached
from job_analysis.schemas import JobInput


def job(title="Junior Developer"):
    return JobInput(title=title, description="Python is required.")


def valid_extraction():
    return json.dumps({
        "required_skills": [{"name": "Python", "evidence_line": 2, "evidence_quote": "Python is required."}],
        "preferred_skills": [], "skill_groups": [], "excluded_skills": [], "languages": [], "experience": None,
        "remote": {"mode": "unspecified", "locations": [], "evidence_line": None, "evidence_quote": None},
    })


class FakeClient:
    model = "@cf/openai/gpt-oss-120b"
    max_output_tokens = 2048
    timeout = 60

    def __init__(self, *responses):
        self.responses = iter(responses)
        self.calls = 0

    def extract(self, prepared_job, feedback, request_budget=None):
        if request_budget is not None:
            request_budget.reserve_request()
        self.calls += 1
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response, {"prompt_tokens": 100, "output_tokens": 50}


class TestRequestBudget(unittest.TestCase):
    def test_limit_stops_before_a_second_request(self):
        budget = RequestBudget(1)
        budget.reserve_request()
        with self.assertRaises(RequestLimitReached):
            budget.reserve_request()
        self.assertEqual(budget.requests_used, 1)

    def test_negative_request_limit_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "cannot be negative"):
            RequestBudget(-1)


class TestBatchAnalysis(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.directory = Path(self.temporary_directory.name)
        self.cache_directory = self.directory / "cache"
        self.report_path = self.directory / "report.json"

    def run_batch(self, jobs, client, **options):
        return analyze_jobs(jobs, client, self.cache_directory, self.report_path, **options)

    def test_duplicate_postings_share_one_completed_analysis(self):
        client = FakeClient(valid_extraction())
        report = self.run_batch([job(), job()], client, max_requests=1)
        self.assertEqual(client.calls, 1)
        self.assertEqual(report.completed, 2)
        self.assertEqual(report.requests_used, 1)
        self.assertEqual(report.cache_hits, 1)
        self.assertFalse(report.jobs[0].from_cache)
        self.assertTrue(report.jobs[1].from_cache)

    def test_saved_cache_works_with_a_zero_request_budget(self):
        self.run_batch([job()], FakeClient(valid_extraction()))
        client = FakeClient()
        report = self.run_batch([job()], client, max_requests=0)
        self.assertEqual(client.calls, 0)
        self.assertEqual(report.requests_used, 0)
        self.assertEqual(report.completed, 1)
        self.assertTrue(report.jobs[0].from_cache)

    def test_changed_input_is_analyzed_again(self):
        client = FakeClient(valid_extraction(), valid_extraction())
        self.run_batch([job()], client)
        report = self.run_batch([job("Junior Backend Developer")], client)
        self.assertEqual(client.calls, 2)
        self.assertFalse(report.jobs[0].from_cache)

    def test_changed_model_or_generation_settings_do_not_reuse_the_cache(self):
        self.run_batch([job()], FakeClient(valid_extraction()))
        for setting, value in [("model", "@cf/openai/gpt-oss-20b"),
                               ("max_output_tokens", 4096), ("timeout", 240)]:
            with self.subTest(setting=setting):
                client = FakeClient(valid_extraction())
                setattr(client, setting, value)
                report = self.run_batch([job()], client)
                self.assertEqual(client.calls, 1)
                self.assertFalse(report.jobs[0].from_cache)

    def test_changed_python_processing_does_not_reuse_the_cache(self):
        self.run_batch([job()], FakeClient(valid_extraction()))
        client = FakeClient(valid_extraction())
        with patch("job_analysis.settings.processing_source_hash", return_value="updated-processing"):
            report = self.run_batch([job()], client)
        self.assertEqual(client.calls, 1)
        self.assertFalse(report.jobs[0].from_cache)

    def test_invalid_cache_is_reported_instead_of_silently_calling_the_model(self):
        self.run_batch([job()], FakeClient(valid_extraction()))
        cache_path = next(self.cache_directory.glob("*.json"))
        cache_path.write_text("not JSON", encoding="utf-8")
        client = FakeClient()
        with self.assertRaises(ValidationError):
            self.run_batch([job()], client)
        self.assertEqual(client.calls, 0)

    def test_successful_cache_entry_cannot_be_replaced_with_a_failed_result(self):
        self.run_batch([job()], FakeClient(valid_extraction()))
        cache_path = next(self.cache_directory.glob("*.json"))
        data = json.loads(cache_path.read_text(encoding="utf-8"))
        data["result"].update(status="failed", analysis=None, errors=["incomplete"])
        cache_path.write_text(json.dumps(data), encoding="utf-8")
        client = FakeClient()
        with self.assertRaisesRegex(ValueError, "unsuccessful analysis"):
            self.run_batch([job()], client)
        self.assertEqual(client.calls, 0)

    def test_request_limit_leaves_remaining_jobs_pending(self):
        client = FakeClient(valid_extraction())
        report = self.run_batch([job(), job("Junior Backend Developer")], client, max_requests=1)
        self.assertFalse(report.finished)
        self.assertEqual(report.completed, 1)
        self.assertEqual(report.pending, 1)
        self.assertEqual(report.failed, 0)
        self.assertIn("Request limit reached", report.jobs[1].pending_reason)
        self.assertIsNone(report.jobs[1].result)
        saved = json.loads(self.report_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["pending"], 1)

    def test_resume_only_runs_pending_jobs_and_gets_a_new_run_budget(self):
        jobs = [job(), job("Junior Backend Developer")]
        self.run_batch(jobs, FakeClient(valid_extraction()), max_requests=1)
        client = FakeClient(valid_extraction())
        report = self.run_batch(jobs, client, max_requests=1, resume=True)
        self.assertEqual(client.calls, 1)
        self.assertEqual(report.requests_used, 1)
        self.assertEqual(report.completed, 2)
        self.assertEqual(report.pending, 0)
        self.assertTrue(report.finished)

    def test_validation_retry_counts_as_another_request(self):
        client = FakeClient("invalid JSON", valid_extraction())
        report = self.run_batch([job()], client, max_requests=2)
        self.assertEqual(report.completed, 1)
        self.assertEqual(report.requests_used, 2)
        self.assertEqual(report.jobs[0].result.attempts, 2)

    def test_retry_without_a_remaining_request_is_saved_as_pending(self):
        client = FakeClient("invalid JSON")
        report = self.run_batch([job()], client, max_requests=1)
        self.assertEqual(client.calls, 1)
        self.assertEqual(report.requests_used, 1)
        self.assertEqual(report.pending, 1)
        self.assertEqual(report.failed, 0)
        self.assertEqual(list(self.cache_directory.glob("*.json")), [])

        resumed_client = FakeClient(valid_extraction())
        resumed = self.run_batch([job()], resumed_client, max_requests=1, resume=True)
        self.assertEqual(resumed.completed, 1)
        self.assertEqual(resumed_client.calls, 1)

    def test_failed_analysis_keeps_its_error_and_is_not_cached(self):
        client = FakeClient(CloudflareError("Cloudflare timed out."))
        report = self.run_batch([job()], client)
        self.assertEqual(report.failed, 1)
        self.assertEqual(report.jobs[0].result.errors, ["Cloudflare timed out."])
        self.assertEqual(list(self.cache_directory.glob("*.json")), [])
        resumed_client = FakeClient()
        resumed = self.run_batch([job()], resumed_client, resume=True)
        self.assertEqual(resumed.failed, 1)
        self.assertEqual(resumed_client.calls, 0)

    def test_interruption_keeps_saved_results_and_unprocessed_jobs(self):
        jobs = [job(), job("Junior Backend Developer")]
        client = FakeClient(valid_extraction(), RuntimeError("test interruption"))
        with self.assertRaisesRegex(RuntimeError, "test interruption"):
            self.run_batch(jobs, client)
        saved = json.loads(self.report_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["completed"], 1)
        self.assertEqual(saved["pending"], 1)

        resumed_client = FakeClient(valid_extraction())
        resumed = self.run_batch(jobs, resumed_client, resume=True)
        self.assertEqual(resumed.completed, 2)
        self.assertEqual(resumed_client.calls, 1)

    def test_resume_rejects_changed_settings_before_overwriting_the_report(self):
        self.run_batch([job()], FakeClient(valid_extraction()))
        saved_text = self.report_path.read_text(encoding="utf-8")
        client = FakeClient()
        client.model = "@cf/openai/gpt-oss-20b"
        with self.assertRaisesRegex(ValueError, "settings changed"):
            self.run_batch([job()], client, resume=True)
        self.assertEqual(self.report_path.read_text(encoding="utf-8"), saved_text)
        self.assertEqual(client.calls, 0)

    def test_resume_rejects_changed_inputs(self):
        self.run_batch([job()], FakeClient(valid_extraction()))
        client = FakeClient()
        with self.assertRaisesRegex(ValueError, "inputs or their order changed"):
            self.run_batch([job("Senior Developer")], client, resume=True)
        self.assertEqual(client.calls, 0)

    def test_pause_applies_between_model_jobs(self):
        client = FakeClient(valid_extraction(), valid_extraction())
        with patch("job_analysis.batch.time.sleep") as pause:
            self.run_batch([job(), job("Junior Backend Developer")], client, pause_seconds=30)
        pause.assert_called_once_with(30)

    def test_invalid_batch_options_make_no_model_request(self):
        for jobs, options in [([], {}), ([job()], {"max_requests": -1}),
                              ([job()], {"pause_seconds": 61})]:
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.run_batch(jobs, FakeClient(), **options)

    def test_cli_returns_a_distinct_exit_code_for_pending_jobs(self):
        input_path = self.directory / "jobs.json"
        input_path.write_text(json.dumps([job().model_dump()]), encoding="utf-8")
        with redirect_stdout(StringIO()), patch("analyze_jobs.create_cloudflare_client", return_value=FakeClient()):
            exit_code = main(["--file", str(input_path), "--output", str(self.report_path),
                              "--cache-directory", str(self.cache_directory), "--max-requests", "0"])
        self.assertEqual(exit_code, 3)
        self.assertEqual(json.loads(self.report_path.read_text(encoding="utf-8"))["pending"], 1)

    def test_provider_limit_stops_new_calls_and_preserves_completed_jobs(self):
        jobs = [job(), job("Junior Backend Developer"), job("Junior Frontend Developer"), job()]
        client = FakeClient(valid_extraction(), RequestLimitReached("Cloudflare rate limit reached."))
        report = self.run_batch(jobs, client)
        self.assertEqual(client.calls, 2)
        self.assertEqual(report.completed, 2)
        self.assertEqual(report.pending, 2)
        self.assertEqual(report.failed, 0)
        self.assertTrue(report.jobs[3].from_cache)
        self.assertIn("Cloudflare rate limit", report.jobs[2].pending_reason)
        resumed = self.run_batch(jobs, FakeClient(valid_extraction(), valid_extraction()), resume=True)
        self.assertTrue(resumed.finished)
        self.assertEqual(resumed.completed, 4)


if __name__ == "__main__":
    unittest.main()
