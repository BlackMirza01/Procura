from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
UPLOAD_DIR = ROOT / "uploads"
OUTBOX_DIR = ROOT / "outbox"
FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PROCURA_", env_file=".env", extra="ignore")

    secret_key: str = "dev-only-procura-secret-key-change-me-32b"
    database_url: str = f"sqlite:///{DATA_DIR / 'procura.db'}"
    checkpoint_db: str = str(DATA_DIR / "checkpoints.db")
    token_expire_minutes: int = 1440
    max_steps: int = 25
    max_cost_eur: float = 0.50
    cors_origins: str = "http://127.0.0.1:5206,http://localhost:5206"
    fake_token_price_per_1k: float = 0.002  # pretend pricing for the counters


@lru_cache
def get_settings() -> Settings:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    OUTBOX_DIR.mkdir(parents=True, exist_ok=True)
    return Settings()
