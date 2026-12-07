"""Send a masked CV text to Workers AI. It shares the credentials and local usage limits of the job analysis."""

import json
import time

import tiktoken

from job_analysis.cloudflare_client import CloudflareClient, CloudflareError
from job_analysis.request_budget import RequestBudget, RequestLimitReached
from job_analysis.usage_budget import calculate_neurons

from .prompts import SYSTEM_PROMPT
from .schemas import ModelProfileExtraction

# A profile answer is much shorter than a job analysis. A smaller output limit leaves room for the CV text.
PROFILE_MAX_OUTPUT_TOKENS = 2048
MAX_WAIT_FOR_MINUTE_LIMIT_SECONDS = 60


class ProfileModelClient:
    def __init__(self, cloudflare_client: CloudflareClient):
        self.cloudflare_client = cloudflare_client

    def generate(self, cv_text: str, feedback: list[str],
                 request_budget: RequestBudget | None = None) -> tuple[str, dict]:
        client = self.cloudflare_client
        if request_budget is not None:
            request_budget.check_available()
        client.require_credentials()

        instruction = "CV_TEXT:\n" + cv_text + "\nEND_CV_TEXT"
        if feedback:
            instruction += "\nCorrect these previous validation errors:\n" + "\n".join(feedback)
        payload = {
            "model": client.model,
            "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                         {"role": "user", "content": instruction}],
            "response_format": {"type": "json_schema", "json_schema": {
                "name": "candidate_profile", "strict": True,
                "schema": ModelProfileExtraction.model_json_schema(),
            }},
            "stream": False, "temperature": 0, "max_tokens": PROFILE_MAX_OUTPUT_TOKENS,
        }
        request_id = self.reserve_usage(payload, bool(feedback), request_budget)
        result = client.request("POST", "/v1/chat/completions", payload)
        return self.read_answer(result, request_id)

    def reserve_usage(self, payload: dict, is_correction: bool, request_budget: RequestBudget | None) -> int:
        client = self.cloudflare_client
        tokenizer = tiktoken.get_encoding("o200k_harmony")
        # The JSON wrapper and extra tokens leave room for the provider's chat template.
        estimated_prompt_tokens = len(tokenizer.encode(
            json.dumps(payload, ensure_ascii=False), disallowed_special=(),
        )) + 512
        reserved_tokens = estimated_prompt_tokens + PROFILE_MAX_OUTPUT_TOKENS
        if reserved_tokens > client.usage_budget.tokens_per_minute:
            raise CloudflareError("The CV text is too long for the local per-minute token budget. Use a shorter CV.")
        reserved_neurons = calculate_neurons(client.model, estimated_prompt_tokens, PROFILE_MAX_OUTPUT_TOKENS)

        try:
            return client.usage_budget.reserve(
                client.account_id, client.model, reserved_tokens, reserved_neurons, request_budget,
            )
        except RequestLimitReached as error:
            # A correction follows right after the first answer. Wait if the minute limit ends soon.
            if not is_correction or error.limit_type != "minute" or error.retry_at is None:
                raise
            wait_seconds = max(0, error.retry_at - time.time())
            if wait_seconds > MAX_WAIT_FOR_MINUTE_LIMIT_SECONDS:
                raise
            time.sleep(wait_seconds)
            return client.usage_budget.reserve(
                client.account_id, client.model, reserved_tokens, reserved_neurons, request_budget,
            )

    def read_answer(self, result: dict, request_id: int) -> tuple[str, dict]:
        client = self.cloudflare_client
        metadata = {"prompt_tokens": None, "output_tokens": None}
        if "usage" in result:
            usage = result["usage"]
            if not isinstance(usage, dict):
                raise CloudflareError("Cloudflare returned invalid token usage; the full reservation is kept.")
            prompt_tokens = usage.get("prompt_tokens")
            output_tokens = usage.get("completion_tokens")
            if any(type(count) is not int or count < 0 for count in (prompt_tokens, output_tokens)):
                raise CloudflareError("Cloudflare returned invalid token usage; the full reservation is kept.")
            neurons = calculate_neurons(client.model, prompt_tokens, output_tokens)
            client.usage_budget.record_usage(request_id, prompt_tokens + output_tokens, neurons)
            metadata = {"prompt_tokens": prompt_tokens, "output_tokens": output_tokens}
        # Usage is optional in Workers AI. Without it, the full reservation stays.

        choices = result.get("choices")
        if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
            raise CloudflareError("Cloudflare returned no single CV analysis choice.", **metadata)
        choice = choices[0]
        if choice.get("finish_reason") != "stop":
            raise CloudflareError("Cloudflare output was incomplete or refused. Try a shorter CV.", **metadata)
        message = choice.get("message")
        if not isinstance(message, dict):
            raise CloudflareError("Cloudflare returned an invalid CV analysis message.", **metadata)
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise CloudflareError("Cloudflare returned no CV analysis text.", **metadata)
        return content, metadata

