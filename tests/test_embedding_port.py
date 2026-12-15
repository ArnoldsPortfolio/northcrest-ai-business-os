"""The embedding port uses OpenAI when a key is set, and the hash otherwise."""

from northcrest_harness.embedding import HashEmbedder, OpenAIEmbedder, embedding_port, fitted_vector, reindex
from northcrest_harness.knowledge import KnowledgeAnswer, MemoryIndex


def test_missing_key_uses_the_hash_at_model_width() -> None:
    embedder = embedding_port("")
    assert isinstance(embedder, HashEmbedder)
    assert embedder.dim == 1536
    vector = embedder.embed("open weekdays")
    assert len(vector) == 1536


def test_a_key_selects_the_openai_model_without_calling_it() -> None:
    embedder = embedding_port("test-key")
    assert isinstance(embedder, OpenAIEmbedder)
    assert embedder.model == "text-embedding-3-small"
    assert embedder.dim == 1536


def test_reindex_rewrites_every_chunk_with_the_fallback() -> None:
    embedder = HashEmbedder()
    fresh = reindex([("c1", "open weekdays")], embedder)
    assert fresh[0][0] == "c1"
    assert len(fresh[0][1]) == 1536


def test_hash_fallback_matches_a_narrow_column() -> None:
    fitted = fitted_vector(OpenAIEmbedder("test-key"), "open weekdays", 32)
    assert len(fitted) == 32
    assert len(fitted_vector(HashEmbedder(), "open weekdays", None)) == 1536


def test_dimension_migration_does_not_abort_on_extension_or_alter_failure() -> None:
    from pathlib import Path

    source = Path("alembic/versions/0014_embedding_dimensions.py").read_text(encoding="utf-8")
    assert "EXCEPTION" in source
    assert "CREATE EXTENSION IF NOT EXISTS vector" in source
    assert "RAISE NOTICE" in source


def test_hash_fallback_still_retrieves_inside_one_tenant() -> None:
    embedder = HashEmbedder()
    index = MemoryIndex()
    body = "We are open weekdays from 8 to 5."
    index.add("tenant-a", body, embedder.embed(body))
    answer = KnowledgeAnswer(index, embedder).answer("tenant-a", "open weekdays")
    assert answer["text"] == body
    assert KnowledgeAnswer(index, embedder).answer("tenant-b", "open weekdays")["calls"] == 0
