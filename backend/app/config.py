from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PLACEHOLDERS = ("change-me", "changeme", "dev-only", "replace-me")

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
UPLOAD_DIR = ROOT / "uploads"
OUTBOX_DIR = ROOT / "outbox"
FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PROCURA_", env_file=".env", extra="ignore")

    secret_key: str = Field(min_length=32)
    database_url: str = f"sqlite:///{DATA_DIR / 'procura.db'}"
    checkpoint_db: str = str(DATA_DIR / "checkpoints.db")
    token_expire_minutes: int = 1440
    seed_demo_data: bool = False
    login_max_failures: int = 5
    login_window_seconds: int = 900
    max_upload_bytes: int = 10 * 1024 * 1024
    max_files_per_case: int = 10
    max_steps: int = 25
    max_cost_eur: float = 0.50
    cors_origins: str = "http://127.0.0.1:5206,http://localhost:5206"
    fake_token_price_per_1k: float = 0.002  # pretend pricing for the counters

    @field_validator("secret_key")
    @classmethod
    def _no_placeholder(cls, value: str) -> str:
        if any(p in value.lower() for p in _PLACEHOLDERS):
            raise ValueError("PROCURA_SECRET_KEY must not be a placeholder value")
        return value


@lru_cache
def get_settings() -> Settings:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    OUTBOX_DIR.mkdir(parents=True, exist_ok=True)
    return Settings()  # type: ignore[call-arg]
