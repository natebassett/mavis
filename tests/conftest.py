"""Rules for every test."""

import sys

import pytest


@pytest.fixture(autouse=True)
def no_embedding_model(monkeypatch):
    """Behave as if search by meaning is not installed, because loading it is slow and heavy."""
    monkeypatch.setitem(sys.modules, "sentence_transformers", None)
