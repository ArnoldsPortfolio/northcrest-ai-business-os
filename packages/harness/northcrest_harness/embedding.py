"""Embedding port. A real model when a key is set, otherwise the hash fallback."""

import hashlib
import math
import os
from typing import Protocol

_DIM = 1536
_MODEL = "text-embedding-3-small"


class EmbeddingPort(Protocol):
    dim: int

    def embed(self, text: str) -> list[float]: ...


class HashEmbedder:
    """Local fallback. Width matches the column: 1536 after the migration, 32 if it could not run."""

    def __init__(self, width: int = _DIM) -> None:
        self.dim = width

    def embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dim
        for token in (text or "").lower().split():
            digest = hashlib.sha256(token.encode()).digest()
            bucket = int.from_bytes(digest[:2], "big") % self.dim
            vector[bucket] += 1.0
        return _unit(vector)


class OpenAIEmbedder:
    """text-embedding-3-small. Tests must not call embed without a network fake."""

    dim = _DIM
    model = _MODEL

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    def embed(self, text: str) -> list[float]:
        import httpx

        response = httpx.post(
            "https://api.openai.com/v1/embeddings",
            headers={"Authorization": f"Bearer {self._api_key}"},
            json={"model": self.model, "input": text or ""},
            timeout=20.0,
        )
        response.raise_for_status()
        values = response.json()["data"][0]["embedding"]
        return [float(item) for item in values]


def embedding_port(api_key: str | None = None) -> EmbeddingPort:
    key = os.environ.get("OPENAI_API_KEY", "") if api_key is None else api_key
    if not str(key).strip():
        return HashEmbedder()
    return OpenAIEmbedder(str(key).strip())


def fitted_vector(embedder: EmbeddingPort, text: str, width: int | None) -> list[float]:
    """Use the port vector, or the hash fallback when the stored column is a different width."""
    if width is not None and getattr(embedder, "dim", width) != width:
        return HashEmbedder(width).embed(text)
    return embedder.embed(text)


def reindex(rows: list[tuple[str, str]], embedder: EmbeddingPort) -> list[tuple[str, list[float]]]:
    """Return id and a fresh vector for each chunk body."""
    return [(chunk_id, embedder.embed(body)) for chunk_id, body in rows]


def _unit(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]
