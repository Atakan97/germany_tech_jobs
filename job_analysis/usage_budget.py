"""Keep local request, token and neuron budgets across process restarts."""

import math
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from .request_budget import RequestBudget, RequestLimitReached

DEFAULT_USAGE_FILE = Path(__file__).resolve().parent.parent / "artifacts/cloudflare-usage.sqlite3"
# Published neurons per million input and output tokens, checked on 2026-10-21.
MODEL_NEURON_RATES = {
    "@cf/openai/gpt-oss-120b": (31818, 68182),
    "@cf/openai/gpt-oss-20b": (18182, 27273),
}


def calculate_neurons(model: str, prompt_tokens: int, output_tokens: int) -> int:
    input_rate, output_rate = MODEL_NEURON_RATES[model]
    return math.ceil((prompt_tokens * input_rate + output_tokens * output_rate) / 1_000_000)


class UsageBudget:
    def __init__(self, path=DEFAULT_USAGE_FILE, daily_requests=10, daily_tokens=30000,
                 tokens_per_minute=8000, daily_neurons=9000):
        if not 1 <= daily_requests <= 1000:
            raise ValueError("daily_requests must be between 1 and 1000.")
        if not 1 <= daily_tokens <= 200000:
            raise ValueError("daily_tokens must be between 1 and 200000.")
        if not 1 <= tokens_per_minute <= 8000:
            raise ValueError("tokens_per_minute must be between 1 and 8000.")
        if not 1 <= daily_neurons <= 10000:
            raise ValueError("daily_neurons must be between 1 and 10000.")
        self.path = Path(path)
        self.daily_requests = daily_requests
        self.daily_tokens = daily_tokens
        self.tokens_per_minute = tokens_per_minute
        self.daily_neurons = daily_neurons

    def connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=10)
        connection.execute("""CREATE TABLE IF NOT EXISTS requests (
            id INTEGER PRIMARY KEY, account_id TEXT NOT NULL, model TEXT NOT NULL,
            created_at REAL NOT NULL, reserved_tokens INTEGER NOT NULL, actual_tokens INTEGER,
            reserved_neurons INTEGER NOT NULL, actual_neurons INTEGER
        )""")
        connection.execute("""CREATE TABLE IF NOT EXISTS cooldowns (
            account_id TEXT PRIMARY KEY, retry_at REAL NOT NULL
        )""")
        return connection

    def reserve(self, account_id: str, model: str, tokens: int, neurons: int,
                request_budget: RequestBudget | None = None) -> int:
        if not account_id:
            raise ValueError("An account ID is required for usage accounting.")
        if tokens <= 0 or tokens > self.tokens_per_minute:
            raise ValueError("The request must fit the configured per-minute token budget.")
        if neurons <= 0:
            raise ValueError("A request must reserve at least one neuron.")
        now = time.time()
        day_start = now - now % 86400
        with closing(self.connect()) as connection, connection:
            # One transaction protects the shared account allowance from two local workers.
            connection.execute("BEGIN IMMEDIATE")
            cooldown = connection.execute(
                "SELECT retry_at FROM cooldowns WHERE account_id = ?", (account_id,),
            ).fetchone()
            if cooldown is not None and cooldown[0] > now:
                self.raise_limit("Cloudflare cooldown is active", cooldown[0])
            daily_count, daily_tokens, daily_neurons = connection.execute(
                """SELECT COUNT(*), COALESCE(SUM(COALESCE(actual_tokens, reserved_tokens)), 0),
                          COALESCE(SUM(COALESCE(actual_neurons, reserved_neurons)), 0)
                   FROM requests WHERE account_id = ? AND created_at >= ?""", (account_id, day_start),
            ).fetchone()
            if daily_count >= self.daily_requests or daily_tokens + tokens > self.daily_tokens:
                self.raise_limit("Local daily request or token budget reached", day_start + 86400)
            if daily_neurons + neurons > self.daily_neurons:
                self.raise_limit("Local daily neuron budget reached", day_start + 86400)
            minute_count, minute_tokens = connection.execute(
                """SELECT COUNT(*), COALESCE(SUM(COALESCE(actual_tokens, reserved_tokens)), 0)
                   FROM requests WHERE account_id = ? AND created_at > ?""", (account_id, now - 60),
            ).fetchone()
            if minute_count >= 30 or minute_tokens + tokens > self.tokens_per_minute:
                self.raise_limit("Local per-minute budget reached", now + 60, limit_type="minute")
            if request_budget is not None:
                request_budget.reserve_request()
            cursor = connection.execute(
                """INSERT INTO requests (account_id, model, created_at, reserved_tokens, reserved_neurons)
                   VALUES (?, ?, ?, ?, ?)""", (account_id, model, now, tokens, neurons),
            )
            return cursor.lastrowid

    def record_usage(self, request_id: int, tokens: int, neurons: int) -> None:
        if tokens < 0 or neurons < 0:
            raise ValueError("Actual token and neuron usage cannot be negative.")
        with closing(self.connect()) as connection, connection:
            connection.execute("UPDATE requests SET actual_tokens = ?, actual_neurons = ? WHERE id = ?",
                               (tokens, neurons, request_id))

    def set_cooldown(self, account_id: str, seconds: float) -> None:
        if not math.isfinite(seconds) or seconds < 0:
            raise ValueError("Cooldown must be finite and cannot be negative.")
        with closing(self.connect()) as connection, connection:
            connection.execute(
                """INSERT INTO cooldowns (account_id, retry_at) VALUES (?, ?)
                   ON CONFLICT(account_id) DO UPDATE SET retry_at = MAX(retry_at, excluded.retry_at)""",
                (account_id, time.time() + seconds),
            )

    @staticmethod
    def raise_limit(reason: str, retry_at: float, limit_type=None) -> None:
        retry_time = datetime.fromtimestamp(retry_at, timezone.utc).isoformat()
        raise RequestLimitReached(f"{reason}. Resume after {retry_time}.", retry_at=retry_at,
                                  limit_type=limit_type)
