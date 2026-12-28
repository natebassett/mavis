"""Settings come from the environment first, then .env, then the defaults."""

from pathlib import Path

import pytest

from mavis.config import load_settings, private_folder
from mavis.errors import StartupError


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch, tmp_path):
    for key in ("LOG_LEVEL", "DATABASE_PATH", "LANGUAGE_MODEL"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "private"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "private"))
    monkeypatch.chdir(tmp_path)


def test_defaults_keep_private_data_out_of_the_project(tmp_path):
    settings = load_settings()

    assert settings.log_level == "INFO"
    assert private_folder().parent == tmp_path / "private"
    assert settings.log_path == private_folder() / "logs" / "mavis.log"
    assert settings.database_path == private_folder() / "mavis.sqlite3"
    assert settings.uses_private_folder
    assert settings.language_model == ""


@pytest.mark.parametrize(
    ("platform", "variables", "expected"),
    [
        ("win32", {"LOCALAPPDATA": "/local"}, "/local/Mavis"),
        ("win32", {}, "~/AppData/Local/Mavis"),
        ("linux", {"XDG_DATA_HOME": "/data"}, "/data/mavis"),
        ("linux", {"XDG_DATA_HOME": "relative"}, "~/.local/share/mavis"),
        ("linux", {}, "~/.local/share/mavis"),
    ],
)
def test_each_system_has_its_own_private_folder(monkeypatch, platform, variables, expected):
    for name in ("LOCALAPPDATA", "XDG_DATA_HOME"):
        monkeypatch.delenv(name, raising=False)
    for name, value in variables.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr("sys.platform", platform)

    assert private_folder() == Path(expected).expanduser()


def test_environment_wins_over_the_env_file(monkeypatch, tmp_path):
    (tmp_path / ".env").write_text("LOG_LEVEL=debug\nDATABASE_PATH=from-file.sqlite3\n")
    monkeypatch.setenv("DATABASE_PATH", "from-environment.sqlite3")

    settings = load_settings()

    assert settings.log_level == "DEBUG"
    assert settings.database_path == tmp_path / "from-environment.sqlite3"


def test_relative_paths_start_beside_the_env_file(monkeypatch, tmp_path):
    (tmp_path / ".env").write_text("DATABASE_PATH=data/home.sqlite3\n")
    subfolder = tmp_path / "docs"
    subfolder.mkdir()
    monkeypatch.chdir(subfolder)

    assert load_settings().database_path == tmp_path / "data" / "home.sqlite3"


def test_absolute_paths_are_kept(monkeypatch, tmp_path):
    path = tmp_path / "elsewhere" / "home.sqlite3"
    monkeypatch.setenv("DATABASE_PATH", str(path))

    assert load_settings().database_path == Path(path)


def test_blank_values_use_the_default(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "   ")

    assert load_settings().log_level == "INFO"


def test_unknown_log_level_is_refused(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "LOUD")

    with pytest.raises(StartupError, match="LOG_LEVEL"):
        load_settings()


@pytest.mark.parametrize("source", ["environment", "env-file"])
def test_language_model_is_read(monkeypatch, tmp_path, source):
    if source == "environment":
        monkeypatch.setenv("LANGUAGE_MODEL", "qwen3:4b")
    else:
        (tmp_path / ".env").write_text("LANGUAGE_MODEL=qwen3:4b\n")

    assert load_settings().language_model == "qwen3:4b"


@pytest.mark.parametrize("model", ["test:cloud", "test-cloud", "test:CLOUD", "test:ClOuD"])
def test_cloud_models_are_refused(monkeypatch, model):
    monkeypatch.setenv("LANGUAGE_MODEL", model)

    with pytest.raises(StartupError, match="LANGUAGE_MODEL"):
        load_settings()
