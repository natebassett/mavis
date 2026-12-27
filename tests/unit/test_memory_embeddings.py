import sys
import types

import pytest

from mavis.memory import EmbeddingUnavailableError, LocalEmbedder, cosine_similarity


def test_cosine_similarity():
    assert cosine_similarity([1, 0], [2, 0]) == 1.0
    assert cosine_similarity([1, 0], [0, 1]) == 0.0
    assert cosine_similarity([0, 0], [1, 1]) == 0.0


def assert_explains_the_fix(error):
    assert "uv sync --extra semantic" in str(error)
    assert "uv run python -m mavis.memory.embeddings" in str(error)


def test_missing_package(monkeypatch):
    # A None entry makes the import raise ImportError.
    monkeypatch.setitem(sys.modules, "sentence_transformers", None)

    with pytest.raises(EmbeddingUnavailableError) as caught:
        LocalEmbedder().embed(["hello"])

    assert_explains_the_fix(caught.value)


def test_missing_model_files(monkeypatch):
    requests = []

    def load(name, local_files_only):
        requests.append((name, local_files_only))
        raise OSError("not cached")

    fake = types.SimpleNamespace(SentenceTransformer=load)
    monkeypatch.setitem(sys.modules, "sentence_transformers", fake)

    with pytest.raises(EmbeddingUnavailableError) as caught:
        LocalEmbedder().embed(["hello"])

    assert requests == [("all-MiniLM-L6-v2", True)]
    assert_explains_the_fix(caught.value)
