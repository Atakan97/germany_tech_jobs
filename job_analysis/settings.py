"""Record the settings that make an analysis reusable."""

import hashlib
import json
from pathlib import Path

from .extraction import ModelExtraction
from .prompts import PROMPT_VERSION, SYSTEM_PROMPT
from .preparation import PREPARATION_VERSION
from .schemas import JobAnalysis


def processing_source_hash() -> str:
    source_directory = Path(__file__).resolve().parent
    digest = hashlib.sha256()
    description_source = source_directory.parent / "services/description_text.py"
    digest.update(description_source.read_bytes())
    for filename in (
        "preparation.py", "technology_names.py", "seniority.py", "extraction.py",
        "schemas.py", "cloudflare_client.py", "prompts.py", "workflow.py",
        "language_levels.py", "remote_policy.py", "skill_coverage.py", "experience_fields.py",
        "usage_budget.py", "request_budget.py",
    ):
        digest.update(filename.encode("utf-8"))
        digest.update((source_directory / filename).read_bytes())
    return digest.hexdigest()


def schema_hash(model) -> str:
    schema_text = json.dumps(model.model_json_schema(), sort_keys=True)
    return hashlib.sha256(schema_text.encode("utf-8")).hexdigest()


def analysis_settings(client) -> dict:
    return {
        "provider": "cloudflare",
        "model": client.model,
        "prompt_version": PROMPT_VERSION,
        "preparation_version": PREPARATION_VERSION,
        "processing_source_hash": processing_source_hash(),
        "system_prompt_hash": hashlib.sha256(SYSTEM_PROMPT.encode("utf-8")).hexdigest(),
        "analysis_schema_hash": schema_hash(JobAnalysis),
        "extraction_schema_hash": schema_hash(ModelExtraction),
        "max_output_tokens": client.max_output_tokens,
        "request_timeout_seconds": client.timeout,
        "temperature": 0,
        "structured_output": "cloudflare-openai-json-schema",
        "token_estimation": "o200k_harmony-plus-512-v1",
    }
