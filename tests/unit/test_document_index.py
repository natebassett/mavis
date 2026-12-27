"""The words of each person's documents, kept in step with the files and fully removable."""

import pytest

from mavis.database import Database
from mavis.documents import DocumentIndex, SearchUnavailableError, index


@pytest.fixture
def database(tmp_path):
    return Database(tmp_path / "mavis.sqlite3")


@pytest.fixture
def documents(database):
    return DocumentIndex(database)


@pytest.fixture
def notes(tmp_path):
    folder = tmp_path.resolve() / "notes"
    folder.mkdir()
    (folder / "house.txt").write_text("The boiler service is in May.\n\nThe bins go on Friday.")
    return folder


def texts(found):
    return [passage.text for passage in found.passages]


def test_passages_with_every_word_come_before_any_word(documents, notes):
    documents.add("sam", notes)

    assert texts(documents.search("sam", "boiler May")) == ["The boiler service is in May."]
    assert len(texts(documents.search("sam", "boiler Friday"))) == 2


@pytest.mark.parametrize("query", ['"', "boiler AND", "NOT boiler*", "text:boiler (", "\0", "?"])
def test_what_is_typed_is_never_search_syntax(documents, notes, query):
    documents.add("sam", notes)

    documents.search("sam", query)


def test_no_more_than_five_passages_are_returned(documents, notes):
    (notes / "many.md").write_text("\n\n".join(f"pear {n}" for n in range(9)))
    documents.add("sam", notes)

    assert len(documents.search("sam", "pear").passages) == index.MOST_PASSAGES


def test_each_person_reaches_only_their_own(documents, notes):
    documents.add("sam", notes)
    place = documents.places("sam")[0]

    assert documents.places("alex") == ()
    assert documents.search("alex", "boiler").passages == ()
    assert not documents.remove("alex", place.id)

    documents.add("alex", notes)
    assert documents.remove("sam", place.id)
    assert len(documents.search("alex", "boiler").passages) == 1


def test_changed_new_and_removed_files_are_noticed(documents, notes):
    documents.add("sam", notes)

    (notes / "house.txt").write_text("The boiler was replaced.")
    (notes / "car.txt").write_text("Tyres in June.")
    assert texts(documents.search("sam", "boiler")) == ["The boiler was replaced."]
    assert texts(documents.search("sam", "tyres")) == ["Tyres in June."]

    (notes / "car.txt").unlink()
    assert documents.search("sam", "tyres").passages == ()
    assert documents.places("sam")[0].files == 1


@pytest.mark.parametrize("name", ["", "house.txt"], ids=["folder", "file"])
def test_a_deleted_place_is_kept_without_its_words(database, documents, notes, name):
    place = notes / name
    documents.add("sam", place)
    away = place.rename(notes.with_name("away"))

    found = documents.search("sam", "boiler")

    assert (found.passages, found.unread) == ((), (place,))
    assert b"boiler" not in database.path.read_bytes().lower()
    away.rename(place)
    assert len(documents.search("sam", "boiler").passages) == 1


def test_a_place_on_an_unplugged_drive_keeps_its_words(database, documents, notes):
    drive = notes.rename(notes.parent / "drive")
    (drive / "notes").mkdir()
    (drive / "house.txt").rename(drive / "notes" / "house.txt")
    documents.add("sam", drive / "notes")
    drive.rename(drive.with_name("unplugged"))

    assert documents.search("sam", "boiler").unread == (drive / "notes",)
    assert b"boiler" in database.path.read_bytes().lower()


@pytest.mark.parametrize("others", [0, 40])
def test_removing_a_place_leaves_none_of_its_words_in_the_file(database, documents, notes, others):
    other = notes.with_name("other")
    other.mkdir()
    for number in range(others):
        (other / f"{number}.txt").write_text(f"ordinary words {number} " * 200)
    documents.add("sam", other)
    for number in range(20):
        (notes / f"{number}.txt").write_text(f"quokkaberry{number} " + "filler text " * 100)
    documents.add("sam", notes)
    assert b"quokkaberry" in database.path.read_bytes().lower()

    documents.remove("sam", documents.places("sam")[1].id)

    assert documents.search("sam", "quokkaberry7").passages == ()
    kept = database.path.read_bytes().lower()
    assert b"quokka" not in kept
    assert b"boiler" not in kept
    assert str(notes).encode().lower() not in kept


def test_words_of_a_removed_file_leave_the_database(database, documents, notes):
    (notes / "gone.txt").write_text("quokkaberry")
    documents.add("sam", notes)
    (notes / "gone.txt").unlink()

    documents.search("sam", "anything")

    assert b"quokkaberry" not in database.path.read_bytes().lower()


def test_without_word_search_nothing_is_added(documents, notes, monkeypatch):
    missing = index.SEARCH_TABLE.replace("fts5", "no_such_module")
    monkeypatch.setattr(index, "SEARCH_TABLE", missing)

    with pytest.raises(SearchUnavailableError):
        documents.add("sam", notes)
    assert documents.places("sam") == ()


def test_a_place_that_cannot_be_read_is_not_added(documents, notes):
    assert not documents.add("sam", notes / "gone")
    assert documents.places("sam") == ()


def test_reading_slow_files_does_not_hold_up_the_database(database, documents, notes, monkeypatch):
    def read(path):
        # Fails if the index is already writing.
        with database.connect() as connection:
            connection.execute("SELECT 1")
        return ["some words"]

    monkeypatch.setattr(index, "read_passages", read)

    assert documents.add("sam", notes)
    (notes / "new.txt").write_text("more")
    assert len(documents.search("sam", "words").passages) == 2
