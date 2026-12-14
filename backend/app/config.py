from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    # Absolute path, so .env is found no matter which folder the server starts from.
    model_config = SettingsConfigDict(env_file=str(BACKEND_DIR / ".env"), extra="ignore")

    groq_api_key: str = ""
    anthropic_api_key: str = ""
    fred_api_key: str = ""
    finnhub_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_fast_model: str = "openai/gpt-oss-20b"      # used for headline sentiment
    anthropic_model: str = "claude-sonnet-5-5"
    frontend_origin: str = "http://localhost:8000"
    environment: str = "development"
    dev_simulate_yahoo_timeout: bool = False
    database_path: str = str(BACKEND_DIR / "research_desk.db")
    cache_ttl_seconds: int = 300
    yahoo_finance_timeout_seconds: float = 10.0
    yahoo_finance_retries: int = 2
    yahoo_finance_retry_delay_seconds: float = 0.5
    rate_limit_per_minute: int = 20
    auth_rate_limit_per_minute: int = 5
    session_ttl_seconds: int = 60 * 60 * 24 * 7
    session_cookie_name: str = "research_session"
    ngrok_authtoken: str = ""

    # Fundamentals (Yahoo Finance .info) is the slowest call, so it has its own limits.
    fundamentals_timeout_seconds: float = 8.0      # per attempt
    fundamentals_retries: int = 1                  # extra attempts after the first
    fundamentals_backoff_seconds: float = 0.5
    fundamentals_max_concurrency: int = 4          # threads that may be stuck on Yahoo at once

    # Accounts
    session_days: int = 7
    password_iterations: int = 310_000
    auth_rate_limit_per_minute: int = 10


settings = Settings()
