"""Download the embedding model, the one step that needs the internet."""

from mavis.memory.embeddings import MODEL_NAME, EmbeddingUnavailableError, LocalEmbedder

try:
    LocalEmbedder(download=True).embed(["ready"])
except EmbeddingUnavailableError as error:
    raise SystemExit(str(error)) from error
print(f"The {MODEL_NAME} model is ready.")
