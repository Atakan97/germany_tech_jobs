import importlib.util
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

if importlib.util.find_spec("langgraph") is None or importlib.util.find_spec("tiktoken") is None:
    raise unittest.SkipTest("Install requirements-agent.txt to run the optional analyzer tests.")

from job_analysis.request_budget import RequestBudget, RequestLimitReached
from job_analysis.usage_budget import UsageBudget, calculate_neurons

ACCOUNT_ID = "a" * 32
MODEL = "@cf/openai/gpt-oss-120b"


class TestUsageBudget(unittest.TestCase):
    def setUp(self):
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        self.path = Path(temporary_directory.name) / "usage.sqlite3"
        clock_patch = patch("job_analysis.usage_budget.time.time", return_value=1700000000.0)
        self.clock = clock_patch.start()
        self.addCleanup(clock_patch.stop)

    def test_daily_request_limit_survives_a_new_instance(self):
        UsageBudget(self.path, daily_requests=1).reserve(ACCOUNT_ID, MODEL, 100, 10)
        with self.assertRaisesRegex(RequestLimitReached, "daily"):
            UsageBudget(self.path, daily_requests=1).reserve(ACCOUNT_ID, MODEL, 100, 10)

    def test_unknown_usage_keeps_the_full_daily_token_reservation(self):
        budget = UsageBudget(self.path, daily_tokens=1500)
        budget.reserve(ACCOUNT_ID, MODEL, 1000, 10)
        with self.assertRaisesRegex(RequestLimitReached, "daily"):
            budget.reserve(ACCOUNT_ID, MODEL, 501, 10)

    def test_known_usage_replaces_the_reservation(self):
        budget = UsageBudget(self.path, daily_tokens=1500)
        request_id = budget.reserve(ACCOUNT_ID, MODEL, 1000, 10)
        budget.record_usage(request_id, 100, 1)
        budget.reserve(ACCOUNT_ID, MODEL, 1400, 10)
        with self.assertRaisesRegex(RequestLimitReached, "daily"):
            budget.reserve(ACCOUNT_ID, MODEL, 1, 10)

    def test_minute_token_limit_recovers_after_the_window(self):
        budget = UsageBudget(self.path)
        budget.reserve(ACCOUNT_ID, MODEL, 5000, 10)
        with self.assertRaisesRegex(RequestLimitReached, "per-minute"):
            budget.reserve(ACCOUNT_ID, MODEL, 4000, 10)
        self.clock.return_value += 61
        budget.reserve(ACCOUNT_ID, MODEL, 4000, 10)

    def test_daily_allowance_resets_on_the_next_utc_day(self):
        budget = UsageBudget(self.path, daily_requests=1)
        budget.reserve(ACCOUNT_ID, MODEL, 100, 10)
        self.clock.return_value += 86400
        budget.reserve(ACCOUNT_ID, MODEL, 100, 10)

    def test_cooldown_survives_a_new_instance_and_then_expires(self):
        UsageBudget(self.path).set_cooldown(ACCOUNT_ID, 120)
        with self.assertRaisesRegex(RequestLimitReached, "cooldown"):
            UsageBudget(self.path).reserve(ACCOUNT_ID, MODEL, 100, 10)
        self.clock.return_value += 121
        UsageBudget(self.path).reserve(ACCOUNT_ID, MODEL, 100, 10)

    def test_daily_stop_does_not_consume_the_run_budget(self):
        budget = UsageBudget(self.path, daily_requests=1)
        budget.reserve(ACCOUNT_ID, MODEL, 100, 10)
        run_budget = RequestBudget(10)
        with self.assertRaises(RequestLimitReached):
            budget.reserve(ACCOUNT_ID, MODEL, 100, 10, run_budget)
        self.assertEqual(run_budget.requests_used, 0)

    def test_two_local_workers_cannot_spend_the_same_daily_allowance(self):
        def reserve_one_request(worker_number):
            try:
                UsageBudget(self.path, daily_requests=1).reserve(ACCOUNT_ID, MODEL, 100, 10)
                return "reserved"
            except RequestLimitReached:
                return "pending"

        with ThreadPoolExecutor(max_workers=2) as workers:
            outcomes = list(workers.map(reserve_one_request, range(2)))
        self.assertCountEqual(outcomes, ["reserved", "pending"])

    def test_invalid_limits_are_rejected_before_creating_a_ledger(self):
        for options in [{"daily_requests": 0}, {"daily_tokens": -1}, {"tokens_per_minute": 8001},
                        {"daily_neurons": 0}, {"daily_neurons": 10001}]:
            with self.subTest(options=options), self.assertRaises(ValueError):
                UsageBudget(self.path, **options)
        self.assertFalse(self.path.exists())

    def test_neuron_allowance_is_shared_between_models_on_the_same_account(self):
        budget = UsageBudget(self.path, daily_neurons=100)
        budget.reserve(ACCOUNT_ID, MODEL, 100, 60)
        with self.assertRaisesRegex(RequestLimitReached, "neuron"):
            budget.reserve(ACCOUNT_ID, "@cf/openai/gpt-oss-20b", 100, 41)

    def test_other_accounts_have_their_own_allowance(self):
        budget = UsageBudget(self.path, daily_requests=1, daily_neurons=100)
        budget.reserve(ACCOUNT_ID, MODEL, 100, 100)
        budget.reserve("b" * 32, MODEL, 100, 100)

    def test_known_neuron_estimate_replaces_its_reservation(self):
        budget = UsageBudget(self.path, daily_neurons=100)
        request_id = budget.reserve(ACCOUNT_ID, MODEL, 100, 90)
        budget.record_usage(request_id, 80, 10)
        budget.reserve(ACCOUNT_ID, MODEL, 100, 90)
        with self.assertRaisesRegex(RequestLimitReached, "neuron"):
            budget.reserve(ACCOUNT_ID, MODEL, 1, 1)

    def test_unknown_neuron_usage_stays_reserved_after_restart(self):
        UsageBudget(self.path, daily_neurons=100).reserve(ACCOUNT_ID, MODEL, 100, 90)
        with self.assertRaisesRegex(RequestLimitReached, "neuron"):
            UsageBudget(self.path, daily_neurons=100).reserve(ACCOUNT_ID, MODEL, 100, 11)

    def test_model_pricing_uses_separate_input_and_output_weights(self):
        self.assertEqual(calculate_neurons(MODEL, 1000000, 0), 31818)
        self.assertEqual(calculate_neurons(MODEL, 0, 1000000), 68182)
        self.assertEqual(calculate_neurons("@cf/openai/gpt-oss-20b", 1000000, 1000000), 45455)
        self.assertEqual(calculate_neurons(MODEL, 1, 1), 1)


if __name__ == "__main__":
    unittest.main()
