from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    anthropic_api_key: str = ""
    fred_api_key: str = ""
    finnhub_api_key: str = ""
    llm_model: str = "claude-sonnet-4-5"
    frontend_origin: str = "http://localhost:5173"
    cache_ttl_seconds: int = 300


settings = Settings()
