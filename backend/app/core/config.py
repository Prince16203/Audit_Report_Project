from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    redis_url: str = "redis://localhost:6379/0"
    environment: str = "development"
    auth_mode: str = "dev"  # "dev" = temporary header-based login, replaced by real auth later
    dev_user_email: str = "auditor@demo.local"
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-sonnet-5-6"
    summary_max_tokens: int = 3000
    summary_min_interval_seconds: int = 15  # minimum gap between two generations for one audit


settings = Settings()