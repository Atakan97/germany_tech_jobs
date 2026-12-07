"""Configuration shared by the API and its analysis worker."""

import os
from pathlib import Path

from dotenv import load_dotenv

from job_analysis.cloudflare_client import DEFAULT_MODEL, CloudflareClient


def create_server_client():
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    return CloudflareClient(model=os.environ.get("CLOUDFLARE_MODEL", DEFAULT_MODEL))


def allowed_frontend_origins():
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    value = os.environ.get("API_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    return [origin.strip() for origin in value.split(",") if origin.strip()]
