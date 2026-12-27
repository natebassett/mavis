"""Turning text into vectors so memories can be compared by meaning."""

import math
import os
from collections.abc import Sequence
from typing import Protocol

MODEL_NAME = "all-MiniLM-L6-v2"
HOW_TO_FIX = (
    "Install it with `uv sync --extra semantic`, then run "
    "`uv run python -m mavis.memory.embeddings` to download the model once."
)


class EmbeddingUnavailableError(RuntimeError):
    """Raised when the embedding package or model is not installed."""


class Embedder(Protocol):
    """Anything that can turn texts into vectors."""

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Return one vector for each text, in order."""
        ...


class LocalEmbedder:
    """The sentence-transformers model, loaded from this computer on first use."""

    def __init__(self, download: bool = False) -> None:
        self.download = download
        self._model = None

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Return one vector for each text, in order.

        Raises:
            EmbeddingUnavailableError: The package or the model files are missing.
        """
        if self._model is None:
            self._model = self._load()
        return self._model.encode(texts).tolist()

    def _load(self):
        if not self.download:
            # Otherwise a progress bar appears in the middle of the conversation.
            os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as error:
            raise EmbeddingUnavailableError(
                f"Search by meaning needs the sentence-transformers package. {HOW_TO_FIX}"
            ) from error
        try:
            return SentenceTransformer(MODEL_NAME, local_files_only=not self.download)
        except OSError as error:
            if self.download:
                raise
            raise EmbeddingUnavailableError(
                f"The {MODEL_NAME} model is not on this computer. {HOW_TO_FIX}"
            ) from error


def cosine_similarity(first: Sequence[float], second: Sequence[float]) -> float:
    """Return how alike two vectors point, from -1 to 1, or 0.0 if either is all zeros."""
    length = math.sqrt(math.sumprod(first, first) * math.sumprod(second, second))
    return math.sumprod(first, second) / length if length else 0.0
