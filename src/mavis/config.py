"""Settings read from the environment and an optional .env file."""

from __future__ import annotations

import logging
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values, find_dotenv

from mavis.errors import StartupError

DATABASE_NAME = "mavis.sqlite3"


@dataclass(frozen=True, slots=True)
class Settings:
    """Every setting Mavis uses, already checked."""

    log_level: str
    log_path: Path
    database_path: Path
    # Blank means Mavis uses only its built-in phrases.
    language_model: str = ""
    # The folder with .env in it, where version 0.2.0 kept its data.
    project_folder: Path = Path()

    @property
    def uses_private_folder(self) -> bool:
        """Whether the database is in the usual place, not one chosen with DATABASE_PATH."""
        return self.database_path == private_folder() / DATABASE_NAME

    @property
    def old_database_path(self) -> Path:
        """Where version 0.2.0 kept the database."""
        return self.project_folder / "data" / DATABASE_NAME

    @property
    def old_log_folder(self) -> Path:
        """Where version 0.2.0 kept the log."""
        return self.project_folder / "logs"


def private_folder() -> Path:
    """Return this computer's own folder for Mavis's data, which other programs do not sync.

    The project may be somewhere that OneDrive or Dropbox copies to the internet.
    """
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA")
        return (Path(local) if local else Path.home() / "AppData" / "Local") / "Mavis"
    data = os.environ.get("XDG_DATA_HOME", "")
    # The standard for this variable says to ignore a relative path.
    return (Path(data) if data.startswith("/") else Path.home() / ".local" / "share") / "mavis"


def load_settings() -> Settings:
    """Read settings; real environment variables win over .env, and blank values use the default.

    Raises:
        StartupError: If LOG_LEVEL is not a standard logging level, or LANGUAGE_MODEL is one that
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
        raise StartupError(f"LOG_LEVEL is not a logging level: {log_level!r}.")

    language_model = read("LANGUAGE_MODEL", "")
    # Ollama sends messages to its servers for these, and Mavis must work without the internet.
    if language_model.lower().endswith("cloud"):
        raise StartupError(f"LANGUAGE_MODEL must run on this computer: {language_model!r}.")

    return Settings(
        log_level=log_level,
        log_path=private_folder() / "logs" / "mavis.log",
        # Joining an absolute path to a folder gives the absolute path.
        database_path=root / read("DATABASE_PATH", str(private_folder() / DATABASE_NAME)),
        language_model=language_model,
        project_folder=root,
    )
