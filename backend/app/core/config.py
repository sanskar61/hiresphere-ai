from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "HireSphere AI"
    app_env: str = "development"
    database_url: str = "postgresql+psycopg://localhost/hiresphere"
    redis_url: str = "redis://localhost:6379/0"
    jwt_secret_key: str = ""
    session_cookie_name: str = "hiresphere_session"
    owner_bootstrap_enabled: bool = False
    resume_storage_path: str = "/var/lib/hiresphere/resumes"
    ai_api_key: str = ""
    ai_api_base: str = "https://api.openai.com/v1"
    ai_model: str = "gpt-4o-mini"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
