from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
SPECS_DIR = DATA_DIR / "specs"
TEMPLATES_DIR = DATA_DIR / "templates"
JOBS_DIR = DATA_DIR / "jobs"

for _path in (DATA_DIR, SPECS_DIR, TEMPLATES_DIR, JOBS_DIR):
    _path.mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    qc_username: str = "admin"
    qc_password: str = "changeme"
    qc_secret_key: str = "qc-app-dev-secret-change-me"
    qc_app_host: str = "0.0.0.0"
    qc_app_port: int = 8080
    demo_api_host: str = "0.0.0.0"
    demo_api_port: int = 9000
    session_max_age: int = 60 * 60 * 12  # 12 hours


@lru_cache
def get_settings() -> Settings:
    return Settings()
