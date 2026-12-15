"""Postgres pgvector store. The tenant id is the one already bound on the session."""

from psycopg import Connection

from northcrest_harness.embedding import EmbeddingPort, HashEmbedder


class PgVectorIndex:
    """Reads and writes knowledge_chunks. Queries also filter the bound tenant."""

    def __init__(self, connection: Connection, embedder: EmbeddingPort | None = None) -> None:
        self._connection = connection
        self._embedder = embedder or HashEmbedder()

    def add(self, tenant_id: str, body: str) -> None:
        vector = _literal(self._embedder.embed(body))
        self._connection.execute(
            """
            INSERT INTO knowledge_chunks (tenant_id, body, embedding)
            VALUES (%(tenant)s, %(body)s, %(embedding)s::vector)
            """,
            {"tenant": tenant_id, "body": body, "embedding": vector},
        )

    def search(self, tenant_id: str, question: str, limit: int = 3) -> list[str]:
        vector = _literal(self._embedder.embed(question))
        rows = self._connection.execute(
            """
            SELECT body
            FROM knowledge_chunks
            WHERE tenant_id = %(tenant)s
              AND deleted_at IS NULL
            ORDER BY embedding <=> %(embedding)s::vector
            LIMIT %(limit)s
            """,
            {"tenant": tenant_id, "embedding": vector, "limit": limit},
        ).fetchall()
        return [str(row[0]) for row in rows]


def _literal(vector: list[float]) -> str:
    return "[" + ",".join(f"{value:.6f}" for value in vector) + "]"
