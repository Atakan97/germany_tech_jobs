"""Shared command-line options for the two analysis commands."""

from pathlib import Path

from dotenv import load_dotenv

from .cloudflare_client import DEFAULT_MAX_OUTPUT_TOKENS, DEFAULT_MODEL, SUPPORTED_MODELS, CloudflareClient
from .usage_budget import DEFAULT_USAGE_FILE, UsageBudget


def add_cloudflare_options(parser):
    parser.add_argument("--model", choices=SUPPORTED_MODELS, default=DEFAULT_MODEL)
    parser.add_argument("--timeout", type=float, default=60)
    parser.add_argument("--max-output-tokens", type=int, default=DEFAULT_MAX_OUTPUT_TOKENS,
                        help="Reasoning and JSON answer budget (256 to 4096)")
    parser.add_argument("--usage-file", type=Path, default=DEFAULT_USAGE_FILE,
                        help="Persistent SQLite usage ledger shared by analysis commands")
    parser.add_argument("--daily-requests", type=int, default=10)
    parser.add_argument("--daily-tokens", type=int, default=30000)
    parser.add_argument("--daily-neurons", type=int, default=9000,
                        help="Local neuron estimate per account per UTC day (1 to 10000)")
    parser.add_argument("--tokens-per-minute", type=int, default=8000)


def create_cloudflare_client(arguments):
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    budget = UsageBudget(arguments.usage_file, arguments.daily_requests,
                         arguments.daily_tokens, arguments.tokens_per_minute, arguments.daily_neurons)
    return CloudflareClient(model=arguments.model, timeout=arguments.timeout,
                            max_output_tokens=arguments.max_output_tokens, usage_budget=budget)
