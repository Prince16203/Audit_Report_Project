from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    redis_url: str = "redis://localhost:6379/0"
    environment: str = "development"
    auth_mode: str = "dev"  # "dev" = temporary header-based login, replaced by real auth later
    dev_user_email: str = "auditor@demo.local"


settings = Settings()