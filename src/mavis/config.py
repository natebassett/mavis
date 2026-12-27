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
    # Blank means Mavis uses only its built-in phrases.
    language_model: str = ""


def load_settings() -> Settings:
    """Read settings; real environment variables win over .env, and blank values use the default.

    Raises:
        ValueError: If LOG_LEVEL is not a standard logging level, or LANGUAGE_MODEL is one that
            Ollama runs on its own servers.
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

    language_model = read("LANGUAGE_MODEL", "")
    # Ollama sends messages to its servers for these, and Mavis must work without the internet.
    if language_model.lower().endswith("cloud"):
        raise ValueError(f"LANGUAGE_MODEL must run on this computer: {language_model!r}.")

    return Settings(
        log_level=log_level,
        log_path=root / "logs" / "mavis.log",
        database_path=root / read("DATABASE_PATH", "data/mavis.sqlite3"),
        language_model=language_model,
    )
