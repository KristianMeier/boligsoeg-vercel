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
    scrape_min_interval_s: float = 2.0
    chromium_path: str = ""  # valgfri: eksisterende Chromium-binær til Playwright
    # Vercel: headless Chromium kører i en separat Node-funktion (/api/render)
    render_url: str = ""
    render_secret: str = ""
    vercel_project_production_url: str = ""
    pending_timeout_s: int = 360

    @property
    def render_endpoint(self) -> str:
        if self.render_url:
            return self.render_url
        if self.vercel_project_production_url:
            return f"https://{self.vercel_project_production_url}/api/render"
        return ""

    @property
    def secret(self) -> str:
        return self.session_secret or self.app_password


@lru_cache
def get_settings() -> Settings:
    return Settings()
