import importlib.util
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

if importlib.util.find_spec("tiktoken") is None or importlib.util.find_spec("langgraph") is None:
    raise unittest.SkipTest("Install requirements-agent.txt to run the optional analyzer tests.")

from job_analysis.cloudflare_client import API_URL, CloudflareClient, CloudflareError
from job_analysis.usage_budget import UsageBudget

from cv_profile.model_client import PROFILE_MAX_OUTPUT_TOKENS, ProfileModelClient
from tests.cv_helpers import valid_model_answer

ACCOUNT_ID = "a" * 32


def model_response():
    return {
        "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(valid_model_answer())}}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 80, "total_tokens": 180},
    }


class TestProfileModelClient(unittest.TestCase):
    def setUp(self):
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        self.usage_file = Path(temporary_directory.name) / "usage.sqlite3"
        cloudflare_client = CloudflareClient(
            api_token="test-token", account_id=ACCOUNT_ID, usage_budget=UsageBudget(self.usage_file),
        )
        cloudflare_client.session = Mock()
        self.response = cloudflare_client.session.request.return_value
        self.response.status_code = 200
        self.response.headers = {}
        self.response.json.return_value = model_response()
        tokenizer_patch = patch("cv_profile.model_client.tiktoken.get_encoding")
        self.tokenizer = tokenizer_patch.start().return_value
        self.tokenizer.encode.return_value = [0] * 100
        self.addCleanup(tokenizer_patch.stop)
        self.client = ProfileModelClient(cloudflare_client)
        self.session = cloudflare_client.session

    def test_the_cv_text_and_the_profile_schema_are_sent_to_workers_ai(self):
        content, usage = self.client.generate("Built APIs with Python.", [])
        call = self.session.request.call_args
        self.assertEqual(call.args, ("POST", f"{API_URL}/accounts/{ACCOUNT_ID}/ai/v1/chat/completions"))
        payload = call.kwargs["json"]
        self.assertEqual(payload["response_format"]["json_schema"]["name"], "candidate_profile")
        self.assertTrue(payload["response_format"]["json_schema"]["strict"])
        self.assertEqual(payload["max_tokens"], PROFILE_MAX_OUTPUT_TOKENS)
        self.assertEqual(payload["temperature"], 0)
        self.assertIn("CV_TEXT:\nBuilt APIs with Python.\nEND_CV_TEXT", payload["messages"][1]["content"])
        self.assertEqual(json.loads(content)["years_of_experience"], 0)
        self.assertEqual(usage, {"prompt_tokens": 100, "output_tokens": 80})

    def test_the_real_token_usage_is_saved_in_the_shared_usage_file(self):
        self.client.generate("Built APIs with Python.", [])
        with closing(sqlite3.connect(self.usage_file)) as connection:
            rows = connection.execute("SELECT actual_tokens, reserved_tokens FROM requests").fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], 180)
        self.assertEqual(rows[0][1], 100 + 512 + PROFILE_MAX_OUTPUT_TOKENS)

    def test_validation_errors_are_added_to_a_correction_request(self):
        self.client.generate("CV", ["skills.0.name: Field required"])
        payload = self.session.request.call_args.kwargs["json"]
        self.assertIn("Correct these previous validation errors:\nskills.0.name: Field required",
                      payload["messages"][1]["content"])

    def test_a_cv_text_that_does_not_fit_the_minute_budget_is_rejected_before_the_request(self):
        self.tokenizer.encode.return_value = [0] * 8000
        with self.assertRaisesRegex(CloudflareError, "too long"):
            self.client.generate("CV", [])
        self.session.request.assert_not_called()

    def test_an_incomplete_answer_is_an_explicit_error(self):
        incomplete = model_response()
        incomplete["choices"][0]["finish_reason"] = "length"
        self.response.json.return_value = incomplete
        with self.assertRaisesRegex(CloudflareError, "incomplete or refused"):
            self.client.generate("CV", [])

    def test_missing_credentials_are_reported_before_any_request(self):
        client = ProfileModelClient(CloudflareClient(api_token="", account_id=ACCOUNT_ID,
                                                     usage_budget=UsageBudget(self.usage_file)))
        with self.assertRaisesRegex(CloudflareError, "CLOUDFLARE_API_TOKEN"):
            client.generate("CV", [])


if __name__ == "__main__":
    unittest.main()

