import importlib.util
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

import requests

if importlib.util.find_spec("tiktoken") is None or importlib.util.find_spec("langgraph") is None:
    raise unittest.SkipTest("Install requirements-agent.txt to run the optional analyzer tests.")

from job_analysis import analyze_job
from job_analysis.batch import analyze_jobs
from job_analysis.cloudflare_client import API_URL, DEFAULT_MODEL, CloudflareClient, CloudflareError
from job_analysis.preparation import prepare_job
from job_analysis.request_budget import RequestBudget, RequestLimitReached
from job_analysis.schemas import JobInput
from job_analysis.usage_budget import UsageBudget, calculate_neurons

ACCOUNT_ID = "a" * 32
JOB = JobInput(title="Junior Developer", description="Python is required.")
EXTRACTION = {
    "required_skills": [{"name": "Python", "evidence_line": 2, "evidence_quote": "Python is required."}],
    "preferred_skills": [], "skill_groups": [], "excluded_skills": [], "languages": [], "experience": None,
    "remote": {"mode": "unspecified", "locations": [], "evidence_line": None, "evidence_quote": None},
}


def generation_response():
    return {
        "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(EXTRACTION)}}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 80, "total_tokens": 180},
    }


class TestCloudflareClient(unittest.TestCase):
    def test_correction_waits_for_minute_capacity_without_losing_feedback(self):
        first = generation_response()
        first["choices"][0]["message"]["content"] = "invalid JSON"
        del first["usage"]
        self.response.json.side_effect = [first, generation_response()]
        clock = [100000.0]

        def advance_clock(seconds):
            clock[0] += seconds

        with patch("job_analysis.usage_budget.time.time", side_effect=lambda: clock[0]), patch(
            "job_analysis.cloudflare_client.time.sleep", side_effect=advance_clock,
        ) as wait:
            result = analyze_job(JOB, self.client, RequestBudget(2))
        self.assertEqual(result.status, "completed")
        self.assertEqual(result.attempts, 2)
        self.assertEqual(self.client.session.request.call_count, 2)
        wait.assert_called_once_with(60.0)

    def setUp(self):
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        self.directory = Path(temporary_directory.name)
        self.usage_file = self.directory / "usage.sqlite3"
        self.client = CloudflareClient(api_token="test-token", account_id=ACCOUNT_ID,
                                       usage_budget=UsageBudget(self.usage_file))
        self.client.session = Mock()
        self.response = self.client.session.request.return_value
        self.response.status_code = 200
        self.response.headers = {}
        self.response.json.return_value = generation_response()
        tokenizer_patch = patch("job_analysis.cloudflare_client.tiktoken.get_encoding")
        self.tokenizer = tokenizer_patch.start().return_value
        self.tokenizer.encode.return_value = [0] * 100
        self.addCleanup(tokenizer_patch.stop)

    def test_schema_and_numbered_source_lines_are_sent_to_workers_ai(self):
        budget = RequestBudget(1)
        content, usage = self.client.extract(prepare_job(JOB), [], budget)
        call = self.client.session.request.call_args
        self.assertEqual(call.args, ("POST", f"{API_URL}/accounts/{ACCOUNT_ID}/ai/v1/chat/completions"))
        self.assertFalse(call.kwargs["allow_redirects"])
        self.assertEqual(call.kwargs["headers"]["Authorization"], "Bearer test-token")
        payload = call.kwargs["json"]
        self.assertEqual(payload["max_tokens"], 4096)
        self.assertEqual(payload["model"], DEFAULT_MODEL)
        self.assertEqual(payload["temperature"], 0)
        self.assertFalse(payload["stream"])
        self.assertNotIn("reasoning_effort", payload)
        self.assertEqual(payload["response_format"]["type"], "json_schema")
        self.assertTrue(payload["response_format"]["json_schema"]["strict"])
        output_schema = payload["response_format"]["json_schema"]["schema"]
        self.assertNotIn("seniority", output_schema["properties"])
        self.assertFalse(output_schema["additionalProperties"])
        self.assertIn('"number":2', payload["messages"][1]["content"])
        self.assertEqual(json.loads(content), EXTRACTION)
        self.assertEqual(usage, {"prompt_tokens": 100, "output_tokens": 80})
        self.assertEqual(budget.requests_used, 1)
        with closing(sqlite3.connect(self.usage_file)) as connection:
            actual = connection.execute("SELECT actual_tokens, actual_neurons FROM requests").fetchone()
        self.assertEqual(actual, (180, calculate_neurons(DEFAULT_MODEL, 100, 80)))

    def test_non_text_message_is_rejected_instead_of_becoming_a_success(self):
        self.response.json.return_value["choices"][0]["message"]["content"] = EXTRACTION
        result = analyze_job(JOB, self.client)
        self.assertEqual(result.status, "failed")
        self.assertIsNone(result.analysis)

    def test_missing_token_uses_no_request_or_budget(self):
        self.client.api_token = ""
        budget = RequestBudget(1)
        with self.assertRaisesRegex(CloudflareError, "CLOUDFLARE_API_TOKEN"):
            self.client.extract(prepare_job(JOB), [], budget)
        self.client.session.request.assert_not_called()
        self.assertEqual(budget.requests_used, 0)
        self.assertFalse(self.usage_file.exists())

    def test_missing_or_invalid_account_id_is_rejected_before_http(self):
        for account_id in ["", "../other-account", "not-an-account-id"]:
            with self.subTest(account_id=account_id):
                self.client.account_id = account_id
                with self.assertRaisesRegex(CloudflareError, "CLOUDFLARE_ACCOUNT_ID"):
                    self.client.diagnose()
        self.client.session.request.assert_not_called()

    def test_large_input_is_rejected_without_truncation_or_a_request(self):
        self.tokenizer.encode.return_value = [0] * 9000
        budget = RequestBudget(1)
        with self.assertRaisesRegex(CloudflareError, "exceed the local per-minute"):
            self.client.extract(prepare_job(JOB), [], budget)
        self.client.session.request.assert_not_called()
        self.assertEqual(budget.requests_used, 0)

    def test_neuron_limit_stops_before_http_and_does_not_use_run_allowance(self):
        self.client.usage_budget = UsageBudget(self.usage_file, daily_neurons=1)
        budget = RequestBudget(1)
        with self.assertRaisesRegex(RequestLimitReached, "neuron"):
            self.client.extract(prepare_job(JOB), [], budget)
        self.client.session.request.assert_not_called()
        self.assertEqual(budget.requests_used, 0)

    def test_exhausted_run_budget_does_not_reserve_daily_usage(self):
        with self.assertRaises(RequestLimitReached):
            self.client.extract(prepare_job(JOB), [], RequestBudget(0))
        self.client.session.request.assert_not_called()
        self.assertFalse(self.usage_file.exists())

    def test_connection_error_is_not_retried_and_keeps_both_reservations(self):
        self.client.session.request.side_effect = requests.Timeout("test timeout")
        with self.assertRaisesRegex(CloudflareError, "connection failed or timed out"):
            self.client.extract(prepare_job(JOB), [])
        self.assertEqual(self.client.session.request.call_count, 1)
        with closing(sqlite3.connect(self.usage_file)) as connection:
            reserved, neurons, actual = connection.execute(
                "SELECT reserved_tokens, reserved_neurons, actual_tokens FROM requests",
            ).fetchone()
        self.assertEqual(reserved, 100 + 512 + 4096)
        self.assertEqual(neurons, calculate_neurons(DEFAULT_MODEL, 612, 4096))
        self.assertIsNone(actual)

    def test_rate_limit_persists_the_account_cooldown_without_repeating_requests(self):
        self.response.status_code = 429
        self.response.headers = {"retry-after": "120"}
        with self.assertRaisesRegex(RequestLimitReached, "at least 120 seconds"):
            self.client.extract(prepare_job(JOB), [])
        restarted = CloudflareClient(api_token="test-token", account_id=ACCOUNT_ID,
                                     model="@cf/openai/gpt-oss-20b", usage_budget=UsageBudget(self.usage_file))
        restarted.session = Mock()
        with self.assertRaisesRegex(RequestLimitReached, "cooldown"):
            restarted.extract(prepare_job(JOB), [])
        restarted.session.request.assert_not_called()
        self.assertEqual(self.client.session.request.call_count, 1)

    def test_rate_limit_without_a_header_uses_the_documented_cooldown(self):
        self.response.status_code = 429
        with self.assertRaisesRegex(RequestLimitReached, "at least 60 seconds"):
            self.client.extract(prepare_job(JOB), [])

    def test_credentials_error_does_not_expose_the_token_or_response_body(self):
        self.response.status_code = 401
        self.response.text = "test-token should never be included in the error"
        with self.assertRaises(CloudflareError) as error:
            self.client.extract(prepare_job(JOB), [])
        self.assertIn("credentials", str(error.exception))
        self.assertNotIn("test-token", str(error.exception))
        self.assertEqual(self.client.session.request.call_count, 1)

    def test_payment_required_is_an_explicit_failure(self):
        self.response.status_code = 402
        with self.assertRaisesRegex(CloudflareError, "requires payment"):
            self.client.extract(prepare_job(JOB), [])
        self.assertEqual(self.client.session.request.call_count, 1)

    def test_redirect_is_rejected_instead_of_forwarding_credentials(self):
        self.response.status_code = 307
        with self.assertRaisesRegex(CloudflareError, "HTTP 307"):
            self.client.extract(prepare_job(JOB), [])

    def test_unsuccessful_envelope_is_never_used_as_an_analysis(self):
        self.response.json.return_value["success"] = False
        result = analyze_job(JOB, self.client)
        self.assertEqual(result.status, "failed")
        self.assertIsNone(result.analysis)
        self.assertIn("successful request", result.errors[0])
        self.assertEqual(self.client.session.request.call_count, 1)

    def test_incomplete_output_keeps_known_usage_in_the_failed_result(self):
        self.response.json.return_value["choices"][0]["finish_reason"] = "length"
        result = analyze_job(JOB, self.client)
        self.assertEqual(result.status, "failed")
        self.assertIsNone(result.analysis)
        self.assertIn("incomplete or refused", result.errors[0])
        self.assertEqual(result.prompt_tokens, 100)
        self.assertEqual(result.output_tokens, 80)

    def test_optional_missing_usage_keeps_the_reservation_and_unknown_counts(self):
        del self.response.json.return_value["usage"]
        result = analyze_job(JOB, self.client)
        self.assertEqual(result.status, "completed")
        self.assertIsNone(result.prompt_tokens)
        self.assertIsNone(result.output_tokens)
        with closing(sqlite3.connect(self.usage_file)) as connection:
            actual = connection.execute("SELECT actual_tokens, actual_neurons FROM requests").fetchone()
        self.assertEqual(actual, (None, None))

    def test_unknown_usage_on_one_attempt_is_not_reported_as_a_complete_total(self):
        # Two full reservations must fit the minute budget in this usage test.
        self.client.max_output_tokens = 2048
        first = generation_response()
        first["choices"][0]["message"]["content"] = "invalid JSON"
        del first["usage"]
        self.response.json.side_effect = [first, generation_response()]
        result = analyze_job(JOB, self.client)
        self.assertEqual(result.status, "completed")
        self.assertEqual(result.attempts, 2)
        self.assertIsNone(result.prompt_tokens)
        self.assertIsNone(result.output_tokens)

    def test_invalid_usage_keeps_the_reservation_and_returns_an_explicit_error(self):
        self.response.json.return_value["usage"]["completion_tokens"] = "80"
        with self.assertRaisesRegex(CloudflareError, "invalid token usage"):
            self.client.extract(prepare_job(JOB), [])
        with closing(sqlite3.connect(self.usage_file)) as connection:
            self.assertIsNone(connection.execute("SELECT actual_tokens FROM requests").fetchone()[0])

    def test_invalid_http_json_is_an_explicit_error(self):
        self.response.json.side_effect = requests.exceptions.JSONDecodeError("invalid", "", 0)
        with self.assertRaisesRegex(CloudflareError, "invalid response JSON"):
            self.client.extract(prepare_job(JOB), [])

    def test_access_check_reads_the_catalog_without_a_generation_request(self):
        self.response.json.return_value = {
            "success": True, "errors": [], "result": [{"name": self.client.model}],
        }
        self.assertTrue(self.client.diagnose()["active"])
        call = self.client.session.request.call_args
        self.assertEqual(call.args, ("GET", f"{API_URL}/accounts/{ACCOUNT_ID}/ai/models/search"))
        self.assertEqual(call.kwargs["params"]["search"], self.client.model)
        self.assertFalse(self.usage_file.exists())

    def test_access_check_reports_a_missing_model(self):
        self.response.json.return_value = {"success": True, "errors": [], "result": []}
        with self.assertRaisesRegex(CloudflareError, "not found"):
            self.client.diagnose()

    def test_cached_batch_needs_no_token_or_another_request(self):
        cache = self.directory / "cache"
        first = analyze_jobs([JOB, JOB], self.client, cache, self.directory / "first.json")
        self.assertEqual(first.completed, 2)
        self.assertEqual(first.cache_hits, 1)
        self.assertEqual(self.client.session.request.call_count, 1)
        self.client.api_token = ""
        second = analyze_jobs([JOB], self.client, cache, self.directory / "second.json", max_requests=0)
        self.assertEqual(second.cache_hits, 1)
        self.assertEqual(second.requests_used, 0)
        self.assertEqual(self.client.session.request.call_count, 1)

    def test_invalid_model_or_generation_settings_are_rejected(self):
        for options in [{"model": "unknown"}, {"timeout": 0}, {"timeout": float("nan")},
                        {"max_output_tokens": 8192}]:
            with self.subTest(options=options), self.assertRaises(ValueError):
                CloudflareClient(**options)


if __name__ == "__main__":
    unittest.main()
