"""Postgres pgvector store. The tenant id is the one already bound on the session."""

from psycopg import Connection

from northcrest_harness.embedding import EmbeddingPort, HashEmbedder, fitted_vector


class PgVectorIndex:
    """Reads and writes knowledge_chunks. Queries also filter the bound tenant."""

    def __init__(self, connection: Connection, embedder: EmbeddingPort | None = None) -> None:
        self._connection = connection
        self._embedder = embedder or HashEmbedder()

    def add(self, tenant_id: str, body: str) -> None:
        vector = _literal(fitted_vector(self._embedder, body, self._width()))
        self._connection.execute(
            """
            INSERT INTO knowledge_chunks (tenant_id, body, embedding)
            VALUES (%(tenant)s, %(body)s, %(embedding)s::vector)
            """,
            {"tenant": tenant_id, "body": body, "embedding": vector},
        )

    def search(self, tenant_id: str, question: str, limit: int = 3) -> list[str]:
        vector = _literal(fitted_vector(self._embedder, question, self._width()))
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

    def _width(self) -> int | None:
        try:
            row = self._connection.execute(
                """
                SELECT atttypmod
                FROM pg_attribute
                WHERE attrelid = 'knowledge_chunks'::regclass
                  AND attname = 'embedding'
                  AND NOT attisdropped
                """
            ).fetchone()
        except Exception:
            return None
        if row is None:
            return None
        mod = row[0]
        if mod is None or int(mod) <= 0:
            return None
        return int(mod)


def _literal(vector: list[float]) -> str:
    return "[" + ",".join(f"{value:.6f}" for value in vector) + "]"
