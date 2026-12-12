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
    database_path: str = str(BACKEND_DIR / "research_desk.db")
    cache_ttl_seconds: int = 300
    rate_limit_per_minute: int = 20
    auth_rate_limit_per_minute: int = 5
    session_ttl_seconds: int = 60 * 60 * 24 * 7
    session_cookie_name: str = "research_session"
    ngrok_authtoken: str = ""


settings = Settings()
