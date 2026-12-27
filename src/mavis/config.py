"""Settings read from the environment and an optional .env file."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values, find_dotenv


@dataclass(frozen=True, slots=True)
class Settings:
    """Every setting Mavis uses, already checked."""

    log_level: str
    log_path: Path
    database_path: Path


def load_settings() -> Settings:
    """Read settings; real environment variables win over .env, and blank values use the default.

    Raises:
        ValueError: If LOG_LEVEL is not a standard logging level.
    """
    env_file = find_dotenv(usecwd=True)
    values = {**dotenv_values(env_file), **os.environ} if env_file else dict(os.environ)
    # Relative paths start beside .env, so Mavis uses the same files from any folder.
    root = Path(env_file).parent if env_file else Path.cwd()

    def read(key: str, default: str) -> str:
        return (values.get(key) or "").strip() or default

    log_level = read("LOG_LEVEL", "INFO").upper()
    if log_level not in logging.getLevelNamesMapping():
        raise ValueError(f"LOG_LEVEL is not a logging level: {log_level!r}.")

    return Settings(
        log_level=log_level,
        log_path=root / "logs" / "mavis.log",
        database_path=root / read("DATABASE_PATH", "data/mavis.sqlite3"),
    )
