from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    medisense_env: str = "development"
    medisense_auth_secret: str = "dev-only-change-before-deploy-medisense"
    database_url: str = "postgresql+psycopg://medisense:medisense_dev@localhost:5432/medisense"

    raw_data_dir: Path = _ROOT_DIR / "data" / "data" / "data"
    processed_data_dir: Path = _ROOT_DIR / "data" / "processed"
    artifacts_dir: Path = _ROOT_DIR / "artifacts"
    curated_data_dir: Path = _ROOT_DIR / "data" / "curated"

    max_text_length: int = 10000
    log_raw_text: bool = False
    demo_readonly: bool = False
    allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"


@lru_cache
def get_settings() -> Settings:
    return Settings()
