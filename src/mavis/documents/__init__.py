"""Searching the text files that a person has chosen."""

from mavis.documents.index import DocumentIndex, SearchUnavailableError
from mavis.documents.reading import PlaceTooBigError, find_files, full_path, is_text
from mavis.documents.results import Found, Passage, Place, printable, quoted

__all__ = [
    "DocumentIndex",
    "Found",
    "Passage",
    "Place",
    "PlaceTooBigError",
    "SearchUnavailableError",
    "find_files",
    "full_path",
    "is_text",
    "printable",
    "quoted",
]
