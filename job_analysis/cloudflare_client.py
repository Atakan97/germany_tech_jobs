"""Call Workers AI with a JSON schema and explicit local usage limits."""

import json
import math
import os
import re
import time

import requests
import tiktoken

from .extraction import ModelExtraction
from .preparation import PreparedJob
from .prompts import SYSTEM_PROMPT
from .skill_coverage import find_technology_candidates
from .request_budget import RequestBudget, RequestLimitReached
from .usage_budget import MODEL_NEURON_RATES, UsageBudget, calculate_neurons

DEFAULT_MODEL = "@cf/openai/gpt-oss-120b"
DEFAULT_MAX_OUTPUT_TOKENS = 4096
SUPPORTED_MODELS = tuple(MODEL_NEURON_RATES)
API_URL = "https://api.cloudflare.com/client/v4"


class CloudflareError(RuntimeError):
    def __init__(self, message, prompt_tokens=None, output_tokens=None):
        super().__init__(message)
        self.prompt_tokens = prompt_tokens
        self.output_tokens = output_tokens


class CloudflareClient:
    def __init__(self, model=DEFAULT_MODEL, timeout=60, max_output_tokens=DEFAULT_MAX_OUTPUT_TOKENS,
                 api_token=None, account_id=None, usage_budget=None):
        if model not in SUPPORTED_MODELS:
            raise ValueError(f"Select a supported model: {', '.join(SUPPORTED_MODELS)}.")
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be finite and positive.")
        if not 256 <= max_output_tokens <= 4096:
            raise ValueError("max_output_tokens must be between 256 and 4096.")
        self.model = model
        self.timeout = timeout
        self.max_output_tokens = max_output_tokens
        self.api_token = api_token if api_token is not None else os.environ.get("CLOUDFLARE_API_TOKEN", "")
        self.account_id = account_id if account_id is not None else os.environ.get("CLOUDFLARE_ACCOUNT_ID", "")
        self.api_token = self.api_token.strip()
        self.account_id = self.account_id.strip().lower()
        self.usage_budget = usage_budget if usage_budget is not None else UsageBudget()
        self.session = requests.Session()
        self.session.trust_env = False

    def require_credentials(self):
        if not self.api_token:
            raise CloudflareError("Set CLOUDFLARE_API_TOKEN in your environment or the project's .env file.")
        if re.fullmatch(r"[a-fA-F0-9]{32}", self.account_id) is None:
            raise CloudflareError("Set CLOUDFLARE_ACCOUNT_ID to your 32-character account ID in the project's .env file.")

    def request(self, method, path, payload=None, parameters=None):
        self.require_credentials()
        url = f"{API_URL}/accounts/{self.account_id}/ai{path}"
        try:
            response = self.session.request(
                method, url, json=payload, params=parameters,
                headers={"Authorization": f"Bearer {self.api_token}"},
                timeout=(5, self.timeout), allow_redirects=False,
            )
        except requests.RequestException as error:
            # Keep the reservation. The worker saves a failure that the user can retry.
            raise CloudflareError("Cloudflare connection failed or timed out. Check the connection before retrying.") from error
        if response.status_code == 429:
            retry_after = response.headers.get("retry-after")
            # Without a useful retry time, wait at least 60 seconds before another request.
            seconds = 60.0
            if retry_after is not None and retry_after.replace(".", "", 1).isdigit():
                parsed_seconds = float(retry_after)
                if math.isfinite(parsed_seconds):
                    seconds = max(seconds, parsed_seconds)
            self.usage_budget.set_cooldown(self.account_id, seconds)
            raise RequestLimitReached(f"Cloudflare rate limit reached. Resume in at least {seconds:g} seconds.",
                                      retry_at=time.time() + seconds)
        if response.status_code != 200:
            if response.status_code in {401, 403}:
                raise CloudflareError("Cloudflare rejected the credentials or permissions. Check the account ID and Workers AI token access.")
            if response.status_code == 402:
                raise CloudflareError("Cloudflare requires payment for this request. Check the Workers Free plan and selected model.")
            raise CloudflareError(f"Cloudflare returned HTTP {response.status_code}. The request was not retried.")
        try:
            data = response.json()
        except requests.exceptions.JSONDecodeError as error:
            raise CloudflareError("Cloudflare returned invalid response JSON.") from error
        if not isinstance(data, dict):
            raise CloudflareError("Cloudflare returned an unexpected response body.")
        if data.get("success") is False:
            raise CloudflareError("Cloudflare did not confirm a successful request. Check Workers AI access and usage in the dashboard.")
        return data

    def diagnose(self):
        # Read the model catalog without generating text or using model allowance.
        data = self.request("GET", "/models/search", parameters={"search": self.model, "per_page": 100})
        if data.get("success") is not True or data.get("errors") != []:
            raise CloudflareError("Cloudflare returned an invalid model catalog.")
        models = data.get("result")
        if not isinstance(models, list):
            raise CloudflareError("Cloudflare returned an invalid model catalog.")
        for model in models:
            if isinstance(model, dict) and model.get("name") == self.model:
                return {"provider": "cloudflare", "selected_model": self.model, "active": True}
        raise CloudflareError("The selected Cloudflare model was not found in the account's model catalog.")

    def extract(self, job: PreparedJob, feedback: list[str], request_budget: RequestBudget | None = None):
        if request_budget is not None:
            request_budget.check_available()
        self.require_credentials()
        instruction = "SOURCE_LINES:\n" + json.dumps(
            job.model_input(), ensure_ascii=False, separators=(",", ":"),
        ) + "\nEND_SOURCE_LINES"
        instruction += "\nTECHNOLOGY_CANDIDATES:\n" + json.dumps(
            find_technology_candidates(job), ensure_ascii=False, separators=(",", ":"),
        )
        if feedback:
            instruction += "\nCorrect these previous validation errors:\n" + "\n".join(feedback)
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                         {"role": "user", "content": instruction}],
            "response_format": {"type": "json_schema", "json_schema": {
                "name": "job_extraction", "strict": True, "schema": ModelExtraction.model_json_schema(),
            }},
            "stream": False, "temperature": 0, "max_tokens": self.max_output_tokens,
        }
        tokenizer = tiktoken.get_encoding("o200k_harmony")
        # The JSON wrapper and extra tokens leave room for the provider's chat template.
        estimated_prompt_tokens = len(tokenizer.encode(json.dumps(payload, ensure_ascii=False), disallowed_special=())) + 512
        reserved_tokens = estimated_prompt_tokens + self.max_output_tokens
        if reserved_tokens > self.usage_budget.tokens_per_minute:
            raise CloudflareError("Input and output reservation exceed the local per-minute token budget. "
                                  "Use a shorter posting or a smaller --max-output-tokens value.")
        reserved_neurons = calculate_neurons(self.model, estimated_prompt_tokens, self.max_output_tokens)
        try:
            request_id = self.usage_budget.reserve(
                self.account_id, self.model, reserved_tokens, reserved_neurons, request_budget,
            )
        except RequestLimitReached as error:
            # Keep the correction feedback while a short local minute limit expires.
            if not feedback or error.limit_type != "minute" or error.retry_at is None:
                raise
            wait_seconds = max(0, error.retry_at - time.time())
            if wait_seconds > 60:
                raise
            time.sleep(wait_seconds)
            request_id = self.usage_budget.reserve(
                self.account_id, self.model, reserved_tokens, reserved_neurons, request_budget,
            )
        result = self.request("POST", "/v1/chat/completions", payload)

        metadata = {"prompt_tokens": None, "output_tokens": None}
        if "usage" in result:
            usage = result["usage"]
            if not isinstance(usage, dict):
                raise CloudflareError("Cloudflare returned invalid token usage; the full reservation is kept.")
            prompt_tokens = usage.get("prompt_tokens")
            output_tokens = usage.get("completion_tokens")
            if any(type(count) is not int or count < 0 for count in (prompt_tokens, output_tokens)):
                raise CloudflareError("Cloudflare returned invalid token usage; the full reservation is kept.")
            neurons = calculate_neurons(self.model, prompt_tokens, output_tokens)
            self.usage_budget.record_usage(request_id, prompt_tokens + output_tokens, neurons)
            metadata = {"prompt_tokens": prompt_tokens, "output_tokens": output_tokens}
        # Usage is optional in Workers AI. Without it, keep the full reservation and unknown token counts.
        choices = result.get("choices")
        if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
            raise CloudflareError("Cloudflare returned no single analysis choice.", **metadata)
        choice = choices[0]
        if choice.get("finish_reason") != "stop":
            raise CloudflareError("Cloudflare output was incomplete or refused. Review the posting and output budget.", **metadata)
        message = choice.get("message")
        if not isinstance(message, dict):
            raise CloudflareError("Cloudflare returned an invalid analysis message.", **metadata)
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise CloudflareError("Cloudflare returned no analysis text.", **metadata)
        return content, metadata
