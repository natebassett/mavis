"""Private data moves out of the project safely, and only one Mavis can use it."""

import sqlite3
from contextlib import closing

import pytest

import mavis.database.moving
from mavis.__main__ import main
from mavis.config import load_settings
from mavis.database import DatabaseInUseError, only_user_of, syncing_service
from mavis.errors import StartupError


@pytest.fixture
def folders(monkeypatch, tmp_path):
    """A project with version 0.2.0's data in it, and an empty private folder."""
    for name in ("DATABASE_PATH", "LANGUAGE_MODEL", "LOG_LEVEL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "private"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "private"))
    monkeypatch.setattr("mavis.__main__.configure_logging", lambda settings: None)
    project = tmp_path / "project"
    (project / "logs").mkdir(parents=True)
    (project / "logs" / "mavis.log").write_text("old log")
    (project / ".env").write_text("LOG_LEVEL=INFO\n")
    monkeypatch.chdir(project)
    settings = load_settings()
    write(settings.old_database_path, "I like tea")
    return settings


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("CREATE TABLE IF NOT EXISTS memories (content TEXT)")
        connection.execute("INSERT INTO memories VALUES (?)", (content,))


def read(path):
    with closing(sqlite3.connect(path)) as connection:
        return [row[0] for row in connection.execute("SELECT content FROM memories")]


def run(monkeypatch, *arguments):
    monkeypatch.setattr("sys.argv", ["mavis", *arguments])
    monkeypatch.setattr("sys.stdout.reconfigure", lambda **options: None, raising=False)
    main()


def test_moving_takes_the_database_and_log_and_leaves_nothing_behind(monkeypatch, capsys, folders):
    run(monkeypatch, "--move-data")

    assert read(folders.database_path) == ["I like tea"]
    assert folders.log_path.read_text() == "old log"
    assert [file.name for file in folders.old_database_path.parent.iterdir()] == [
        "mavis.sqlite3.lock"
    ]
    assert str(folders.database_path) in capsys.readouterr().out

    run(monkeypatch, "--move-data")
    assert "Nothing to move" in capsys.readouterr().out
    assert read(folders.database_path) == ["I like tea"]


def test_a_database_from_somewhere_else_can_be_named(monkeypatch, folders, tmp_path):
    write(tmp_path / "other.sqlite3", "from elsewhere")

    run(monkeypatch, "--move-data", str(tmp_path / "other.sqlite3"))

    assert read(folders.database_path) == ["from elsewhere"]
    assert folders.old_database_path.exists()


def test_an_interrupted_move_can_be_finished(monkeypatch, folders):
    def fail(old):
        raise KeyboardInterrupt

    with monkeypatch.context() as patch, pytest.raises(KeyboardInterrupt):
        patch.setattr(mavis.database.moving, "_remove", fail)
        run(patch, "--move-data")
    assert folders.old_database_path.exists() and folders.database_path.exists()

    run(monkeypatch, "--move-data")

    assert not folders.old_database_path.exists()
    assert read(folders.database_path) == ["I like tea"]


def test_databases_that_differ_only_after_a_zero_character_are_both_kept(monkeypatch, folders):
    folders.old_database_path.unlink()
    write(folders.old_database_path, "tea\0green")
    write(folders.database_path, "tea\0black")

    with pytest.raises(SystemExit, match="two different databases"):
        run(monkeypatch, "--move-data")

    assert read(folders.old_database_path) == ["tea\0green"]


def test_the_old_file_cannot_be_opened_by_another_mavis_until_it_has_gone(monkeypatch, folders):
    def remove(old):
        with pytest.raises(DatabaseInUseError), only_user_of(old):
            pass
        return []

    monkeypatch.setattr(mavis.database.moving, "_remove", remove)

    run(monkeypatch, "--move-data")


@pytest.mark.parametrize("name", ["missing.sqlite3", "unrelated.sqlite3", "private"])
def test_a_wrong_file_is_refused_and_left_alone(monkeypatch, folders, tmp_path, name):
    folders.old_database_path.unlink()
    path = tmp_path / name
    if name == "unrelated.sqlite3":
        with closing(sqlite3.connect(path)) as connection:
            connection.execute("CREATE TABLE photos (id)")
    if name == "private":
        path = folders.database_path.with_name("mavis.sqlite3.moving")
        write(path, "a recovered copy")

    with pytest.raises(SystemExit) as stopped:
        run(monkeypatch, "--move-data", str(path))

    assert str(path) in str(stopped.value)
    assert path.exists() is (name != "missing.sqlite3")
    assert not folders.database_path.exists()


def test_a_half_written_copy_is_replaced(monkeypatch, folders):
    unfinished = folders.database_path.with_name("mavis.sqlite3.moving")
    unfinished.parent.mkdir(parents=True)
    unfinished.write_bytes(b"half")

    run(monkeypatch, "--move-data")

    assert read(folders.database_path) == ["I like tea"]
    assert not unfinished.exists()


def test_two_different_databases_are_both_kept(monkeypatch, folders):
    write(folders.database_path, "newer")

    with pytest.raises(SystemExit) as stopped:
        run(monkeypatch, "--move-data")

    assert str(folders.old_database_path) in str(stopped.value)
    assert str(folders.database_path) in str(stopped.value)
    assert read(folders.old_database_path) == ["I like tea"]
    assert read(folders.database_path) == ["newer"]


def test_a_log_that_is_already_there_is_kept(monkeypatch, capsys, folders):
    folders.log_path.parent.mkdir(parents=True)
    folders.log_path.write_text("new log")

    run(monkeypatch, "--move-data")

    assert folders.log_path.read_text() == "new log"
    assert (folders.old_log_folder / "mavis.log").read_text() == "old log"
    assert "already a newer log" in capsys.readouterr().out


def test_a_damaged_database_is_not_moved(monkeypatch, folders):
    folders.old_database_path.write_bytes(b"not a database" * 100)

    with pytest.raises(SystemExit, match="still there"):
        run(monkeypatch, "--move-data")

    assert folders.old_database_path.exists()
    assert not folders.database_path.exists()


def test_moving_waits_until_the_old_setting_is_gone(monkeypatch, folders):
    monkeypatch.setenv("DATABASE_PATH", "data/mavis.sqlite3")

    with pytest.raises(SystemExit, match="Delete that line from .env"):
        run(monkeypatch, "--move-data")

    assert folders.old_database_path.exists()


def test_mavis_does_not_start_while_there_are_two_databases(monkeypatch, folders):
    write(folders.database_path, "newer")

    with pytest.raises(SystemExit, match="There are two databases"):
        run(monkeypatch)


def test_mavis_does_not_start_empty_while_its_data_is_waiting(monkeypatch, folders):
    with pytest.raises(SystemExit, match="--move-data"):
        run(monkeypatch)

    assert not folders.database_path.exists()


def test_a_second_mavis_is_refused(monkeypatch, folders):
    run(monkeypatch, "--move-data")

    with only_user_of(folders.database_path):
        with pytest.raises(DatabaseInUseError):
            with only_user_of(folders.database_path):
                pass
        with pytest.raises(SystemExit, match="already running"):
            run(monkeypatch)

    # The lock ends with the block, so it can be taken again.
    with only_user_of(folders.database_path):
        pass


def test_moving_needs_mavis_to_be_closed(monkeypatch, folders):
    with only_user_of(folders.old_database_path), pytest.raises(StartupError, match="Close it"):
        mavis.database.moving.move_private_data(folders)

    assert read(folders.old_database_path) == ["I like tea"]


@pytest.mark.parametrize(
    ("folder", "service"),
    [
        ("OneDrive/Desktop/mavis", "OneDrive"),
        ("OneDrive - Contoso", "OneDrive"),
        ("dropbox/data", "Dropbox"),
        ("Boxes/data", None),
        ("mavis", None),
    ],
)
def test_synced_folders_are_recognised(monkeypatch, tmp_path, folder, service):
    for name in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        monkeypatch.delenv(name, raising=False)

    assert syncing_service(tmp_path / folder / "mavis.sqlite3") == service


def test_a_renamed_onedrive_folder_is_recognised(monkeypatch, tmp_path):
    monkeypatch.setenv("OneDrive", str(tmp_path / "Cloud"))

    assert syncing_service(tmp_path / "Cloud" / "data") == "OneDrive"


def test_an_interrupted_log_move_removes_the_matching_source(monkeypatch, folders):
    folders.log_path.parent.mkdir(parents=True)
    folders.log_path.write_text("old log")

    run(monkeypatch, "--move-data")

    assert folders.log_path.read_text() == "old log"
    assert not (folders.old_log_folder / "mavis.log").exists()
