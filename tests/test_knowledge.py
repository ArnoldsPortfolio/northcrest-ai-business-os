"""FAQ retrieval stays inside one tenant and makes one model call."""

import os

import psycopg
import pytest
from northcrest_harness.knowledge import HashEmbedder, KnowledgeAnswer, MemoryIndex
from northcrest_harness.vector_store import PgVectorIndex

_HOURS = "We are open from 8 to 5 on weekdays."


def _ready(tenant: str, body: str) -> KnowledgeAnswer:
    embedder = HashEmbedder()
    index = MemoryIndex()
    index.add(tenant, body, embedder.embed(body))
    return KnowledgeAnswer(index, embedder)


def test_answer_uses_the_retrieved_chunk_and_one_call() -> None:
    answer = _ready("tenant-a", _HOURS).answer("tenant-a", "what are your hours")
    assert answer["calls"] == 1
    assert answer["text"] == _HOURS


def test_another_tenant_does_not_see_the_chunk() -> None:
    answer = _ready("tenant-a", _HOURS).answer("tenant-b", "what are your hours")
    assert answer["calls"] == 0
    assert answer["chunks"] == []
    assert "8 to 5" not in answer["text"]


def test_an_unknown_question_does_not_invent_an_answer() -> None:
    answer = KnowledgeAnswer(MemoryIndex()).answer("tenant-a", "do you repair roofs")
    assert answer["calls"] == 0
    assert answer["text"] == "I don't have that in the knowledge base."


def test_pgvector_search_is_limited_to_the_bound_tenant() -> None:
    url = os.environ.get("DATABASE_URL_MIGRATE")
    if not url:
        pytest.skip("no database")
    tenant = "00000000-0000-0000-0000-0000000000aa"
    other = "00000000-0000-0000-0000-0000000000bb"
    try:
        with psycopg.connect(url) as conn:
            conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
            conn.execute("SELECT '[1,0]'::vector(2)")
            present = conn.execute("SELECT to_regclass('public.knowledge_chunks')").fetchone()
    except Exception:
        pytest.skip("vector type is not installed")
    if present is None or present[0] is None:
        pytest.skip("migration 0013 is not applied")
    with psycopg.connect(url) as conn:
        _ensure_tenants(conn, tenant, other)
        store = PgVectorIndex(conn)
        store.add(tenant, _HOURS)
        store.add(other, "We are closed on Sunday.")
        found = store.search(tenant, "open weekdays")
        conn.rollback()
    assert found
    assert found[0] == _HOURS
    assert all("Sunday" not in row for row in found)


def _ensure_tenants(conn, *ids: str) -> None:
    for tenant_id in ids:
        conn.execute(
            """
            INSERT INTO tenants (id, slug, name)
            VALUES (%(id)s, %(slug)s, %(name)s)
            ON CONFLICT (id) DO NOTHING
            """,
            {"id": tenant_id, "slug": f"rag-{tenant_id[-2:]}", "name": "RAG fixture"},
        )
