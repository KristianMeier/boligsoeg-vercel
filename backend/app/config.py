from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    anthropic_api_key: str = ""
    app_password: str = ""
    session_secret: str = ""  # falder tilbage til app_password
    claude_model: str = "claude-sonnet-5-5"
    database_url: str = "sqlite:///data/app.db"
    static_dir: str = ""
    max_adds_per_day: int = 30
    comparison_debounce_s: float = 5.0
    scrape_min_interval_s: float = 2.0
    chromium_path: str = ""  # valgfri: eksisterende Chromium-binær til Playwright
    enable_background: bool = True  # slås fra i tests

    @property
    def secret(self) -> str:
        return self.session_secret or self.app_password


@lru_cache
def get_settings() -> Settings:
    return Settings()
