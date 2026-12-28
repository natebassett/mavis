"""Which files are read from a chosen place, and how they become passages."""

import subprocess
import sys

import pytest

from mavis.documents import reading


def write(folder, name, content="some words"):
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content.encode() if isinstance(content, str) else content)
    return path


def link_folder(link, target):
    """Make a junction on Windows, which needs no special rights, and a symlink elsewhere."""
    if sys.platform == "win32":
        command = ["cmd", "/c", "mklink", "/J", str(link), str(target)]
        subprocess.run(command, check=True, capture_output=True)
    else:
        link.symlink_to(target, target_is_directory=True)


@pytest.fixture
def place(tmp_path):
    folder = tmp_path.resolve() / "notes"
    folder.mkdir()
    return folder


def test_only_visible_text_and_markdown_files_are_found(place):
    for name in ["a.txt", "b.MD", "deep/c.markdown", "d.pdf", ".e.txt", ".git/f.txt"]:
        write(place, name)

    assert list(reading.find_files(place)) == ["a.txt", "b.MD", "deep/c.markdown"]


def test_one_file_can_be_the_place(place):
    assert list(reading.find_files(write(place, "a.txt"))) == ["a.txt"]


def test_a_place_that_is_not_there_is_not_an_empty_one(place):
    assert reading.find_files(place / "gone") is None


def test_a_link_leading_out_is_not_followed(place):
    write(place.parent, "outside/secret.txt")
    link_folder(place / "way-out", place.parent / "outside")

    assert reading.find_files(place) == {}


def test_a_place_swapped_for_a_link_is_treated_as_missing(place):
    write(place.parent, "outside/secret.txt")
    place.rmdir()
    link_folder(place, place.parent / "outside")

    assert reading.find_files(place) is None


def test_big_files_are_left_out(place, monkeypatch):
    monkeypatch.setattr(reading, "MOST_BYTES", 10)
    write(place, "small.txt", "x" * 10)
    write(place, "big.txt", "x" * 11)

    assert list(reading.find_files(place)) == ["small.txt"]


@pytest.mark.parametrize(("limit", "most"), [("MOST_FILES", 2), ("MOST_TEXT_BYTES", 20)])
def test_a_place_that_is_too_big_is_refused_and_never_cut_short(place, monkeypatch, limit, most):
    monkeypatch.setattr(reading, limit, most)
    write(place, "a.txt", "x" * 10)
    write(place, "b.txt", "x" * 10)
    assert len(reading.find_files(place)) == 2

    write(place, "c.txt", "x")

    with pytest.raises(reading.PlaceTooBigError):
        reading.find_files(place)


@pytest.mark.parametrize(
    ("content", "passages"),
    [
        (b"\xef\xbb\xbfone\r\ntwo\r\n\r\nthree", ["one\ntwo", "three"]),
        (b"bad \xff byte", ["bad \ufffd byte"]),
        (b"binary\0file", []),
        (b"  \n\n  ", []),
    ],
)
def test_a_file_is_read_as_paragraphs(place, content, passages):
    assert reading.read_passages(write(place, "a.txt", content)) == passages


def test_a_long_paragraph_is_cut_between_words(place):
    pieces = reading.read_passages(write(place, "a.txt", "word " * 300))

    assert len(pieces) == 3
    assert all(len(piece) <= reading.PASSAGE_LENGTH for piece in pieces)
    assert " ".join(pieces).split() == ["word"] * 300
