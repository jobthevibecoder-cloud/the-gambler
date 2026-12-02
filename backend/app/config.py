# Backend configuration
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file="../.env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        protected_namespaces=("settings_",),
    )

    # Application
    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    frontend_url: str = "http://localhost:3000"

    # Database
    database_url: str = "sqlite:///./data/probabilitz.db"

    # Redis
    redis_url: Optional[str] = "redis://localhost:6379/0"

    # Football Data Provider
    football_data_provider: str = "api_football"
    api_football_key: Optional[str] = None
    sportmonks_token: Optional[str] = None
    football_data_org_key: Optional[str] = None
    api_ninjas_key: Optional[str] = None

    # Odds Provider
    odds_provider: str = "the_odds_api"
    odds_api_key: Optional[str] = None
    betika_country: str = "ke"

    # Model
    model_version: str = "v1-baseline"
    model_artifacts_path: str = "./models/artifacts"

    # Logging
    log_level: str = "INFO"
    log_format: str = "json"

    # Timezone
    app_timezone: str = "Africa/Nairobi"

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def is_development(self) -> bool:
        return self.app_env.lower() == "development"


@lru_cache
def get_settings() -> Settings:
    return Settings()