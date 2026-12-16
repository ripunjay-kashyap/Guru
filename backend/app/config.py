import re
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    gemini_api_key: SecretStr = SecretStr("")
    """One or more keys, comma separated. Only `gemini_keys` should ever unwrap this."""
    gemini_models: str = "gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-flash-latest"
    """Tried in order: when a model is overloaded the next one takes over."""

    database_url: str = f"sqlite:///{BACKEND_DIR / 'data' / 'guru.db'}"
    sqlite_journal_mode: str = "WAL"
    allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    cookie_secure: bool = False
    """Set to true wherever the app is served over HTTPS."""
    session_days: int = 30
    max_upload_bytes: int = Field(default=12 * 1024 * 1024)
    frontend_dist: Path = BACKEND_DIR.parent / "frontend" / "dist"

    @property
    def gemini_keys(self) -> list[str]:
        return [key.strip() for key in self.gemini_api_key.get_secret_value().split(",") if key.strip()]

    @property
    def models(self) -> list[str]:
        return [model.strip() for model in self.gemini_models.split(",") if model.strip()]

    @property
    def origins(self) -> set[str]:
        return {origin.strip().rstrip("/") for origin in self.allowed_origins.split(",") if origin.strip()}

    @property
    def exact_origins(self) -> list[str]:
        return sorted(origin for origin in self.origins if not origin.startswith("https://*."))

    @property
    def origin_regex(self) -> str | None:
        patterns = [
            rf"^https://[^/]+{re.escape(origin.removeprefix('https://*'))}$"
            for origin in sorted(self.origins)
            if origin.startswith("https://*.")
        ]
        return "|".join(patterns) if patterns else None

    def origin_allowed(self, origin: str) -> bool:
        clean = origin.rstrip("/")
        if clean in self.origins:
            return True
        for pattern in self.origins:
            if pattern.startswith("https://*.") and clean.startswith("https://"):
                suffix = pattern.removeprefix("https://*")
                host = clean.removeprefix("https://")
                if host.endswith(suffix) and "/" not in host and len(host) > len(suffix):
                    return True
        return False


@lru_cache
def get_settings() -> Settings:
    return Settings()
