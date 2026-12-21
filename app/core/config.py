from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    app_name: str = "Inverex Inverter Monitor"
    app_env: str = "development"
    simulation_mode: bool = True
    simulation_interval_seconds: float = Field(default=5.0, gt=0, le=60)
    database_path: Path = Path("data/inverex_monitor.db")
    data_retention_days: int | None = Field(default=None, gt=0, le=3650)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )


settings = Settings()
