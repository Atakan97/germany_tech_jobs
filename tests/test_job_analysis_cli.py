import importlib.util
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import Mock, patch

if importlib.util.find_spec("langgraph") is None or importlib.util.find_spec("tiktoken") is None:
    raise unittest.SkipTest("Install requirements-agent.txt to run the optional analyzer tests.")

from analyze_job import main
from analyze_jobs import main as batch_main
from job_analysis.cloudflare_client import CloudflareClient


class TestAnalysisCommands(unittest.TestCase):
    def test_zero_request_single_analysis_is_pending_without_credentials(self):
        client = CloudflareClient(api_token="")
        client.session = Mock()
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(StringIO()), patch(
            "analyze_job.create_cloudflare_client", return_value=client,
        ):
            exit_code = main(["--text", "Python is required.", "--max-requests", "0"])
        self.assertEqual(exit_code, 3)
        self.assertEqual(json.loads(output.getvalue())["status"], "pending")
        client.session.request.assert_not_called()

    def test_zero_request_evaluation_saves_pending_progress(self):
        client = CloudflareClient(api_token="")
        client.session = Mock()
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "progress.json"
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()), patch(
                "analyze_job.create_cloudflare_client", return_value=client,
            ):
                exit_code = main(["--evaluate", "--limit", "1", "--max-requests", "0", "--output", str(path)])
            saved = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(exit_code, 3)
        self.assertEqual(saved["pending"], 1)
        self.assertEqual(saved["failed"], 0)
        self.assertEqual(saved["cases"], [])
        client.session.request.assert_not_called()

    def test_access_check_reports_missing_credentials_without_an_http_call(self):
        client = CloudflareClient(api_token="")
        client.session = Mock()
        errors = StringIO()
        with redirect_stdout(StringIO()), redirect_stderr(errors), patch(
            "analyze_job.create_cloudflare_client", return_value=client,
        ):
            exit_code = main(["--check"])
        self.assertEqual(exit_code, 2)
        self.assertIn("CLOUDFLARE_API_TOKEN", errors.getvalue())
        client.session.request.assert_not_called()

    def test_commands_cannot_overwrite_the_usage_ledger_with_a_report(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "usage.sqlite3"
            path.write_bytes(b"test ledger contents")
            commands = [
                (main, ["--text", "Python is required.", "--output", str(path)]),
                (batch_main, ["--file", "jobs.json", "--output", str(path)]),
            ]
            for command, arguments in commands:
                with self.subTest(command=command.__module__), redirect_stderr(StringIO()):
                    with self.assertRaises(SystemExit) as error:
                        command(arguments + ["--usage-file", str(path)])
                    self.assertEqual(error.exception.code, 2)
                    self.assertEqual(path.read_bytes(), b"test ledger contents")


if __name__ == "__main__":
    unittest.main()
