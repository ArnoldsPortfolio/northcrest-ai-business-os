"""FAQ answers. pgvector retrieval, then one model call. Not a tool loop."""

from dataclasses import dataclass

from northcrest_harness.embedding import EmbeddingPort, HashEmbedder

__all__ = ["Chunk", "ChunkModel", "HashEmbedder", "KnowledgeAnswer", "MemoryIndex"]


@dataclass(frozen=True)
class Chunk:
    tenant_id: str
    body: str
    vector: tuple[float, ...]


class MemoryIndex:
    """In-process index with the same tenant cut the SQL store uses."""

    def __init__(self) -> None:
        self.rows: list[Chunk] = []

    def add(self, tenant_id: str, body: str, vector: list[float]) -> None:
        self.rows.append(Chunk(tenant_id, body, tuple(vector)))

    def search(self, tenant_id: str, vector: list[float], limit: int = 3) -> list[str]:
        scored = [(_dot(row.vector, vector), row.body) for row in self.rows if row.tenant_id == tenant_id]
        scored.sort(key=lambda item: item[0], reverse=True)
        return [body for score, body in scored[:limit] if score > 0]


class ChunkModel:
    """Test double. Repeats the retrieved text and does not invent a fact."""

    def __init__(self) -> None:
        self.calls = 0

    def answer(self, question: str, chunks: list[str]) -> str:
        _ = question
        self.calls += 1
        if not chunks:
            return ""
        return chunks[0]


class KnowledgeAnswer:
    """One retrieval and at most one model call."""

    def __init__(self, index: MemoryIndex, embedder: EmbeddingPort | None = None, model: ChunkModel | None = None) -> None:
        self._index = index
        self._embedder = embedder or HashEmbedder()
        self._model = model or ChunkModel()

    def answer(self, tenant_id: str, question: str) -> dict:
        chunks = self._index.search(tenant_id, self._embedder.embed(question))
        if not chunks:
            return {"text": "I don't have that in the knowledge base.", "calls": 0, "chunks": []}
        text = self._model.answer(question, chunks)
        return {"text": text, "calls": 1, "chunks": chunks}


def _dot(left: tuple[float, ...], right: list[float]) -> float:
    return sum(a * b for a, b in zip(left, right, strict=True))
