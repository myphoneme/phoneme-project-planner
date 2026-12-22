"""Application settings, read from environment variables or backend/.env."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent  # the backend/ folder


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore")

    app_name: str = "Phoneme Project Planner"
    # Address users open in the browser. Used to build links in emails.
    app_url: str = "http://localhost:5173"

    # Signing key for login tokens. MUST be set to a long random value in production.
    secret_key: str = "dev-insecure-change-me"
    token_hours: int = 12

    # SQLite file. Keep it OUTSIDE the cloned repo folder in production.
    database_path: str = str(BASE_DIR / "data" / "planner.db")

    # Phoneme AI gateway (OpenAI-compatible)
    phoneme_api_base: str = "https://ai.phoneme.in/v1"
    phoneme_api_key: str = ""
    llm_model: str = "llama3.2:3b"
    # Limits of the current gateway. Raise these when a bigger model is installed.
    llm_context_tokens: int = 4096
    llm_output_tokens: int = 1024
    # The gateway prepends its own instructions (~600 tokens measured on 22 Dec 2026).
    llm_overhead_tokens: int = 620
    llm_timeout: int = 180
    llm_web_search: bool = True

    # Email (leave smtp_host empty in development: links are written to data/outbox.log)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "planner@phoneme.in"
    smtp_starttls: bool = True
    smtp_security: str = ""  # "starttls", "ssl" or "none"; empty = decide from the port
    smtp_from_email: str = ""
    smtp_from_name: str = ""

    # First administrator, created on first start if the database has no users
    admin_email: str = ""
    admin_name: str = "Administrator"


@lru_cache
def get_settings() -> Settings:
    return Settings()
