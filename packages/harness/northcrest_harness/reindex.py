"""Re-embed knowledge chunks after the vector width changes. No network unless a key is set."""

from northcrest_harness.embedding import embedding_port, reindex


def main() -> None:
    import os

    import psycopg

    url = os.environ.get("DATABASE_URL_MIGRATE") or os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL is not set")
    embedder = embedding_port()
    with psycopg.connect(url) as conn:
        rows = conn.execute("SELECT id::text, body FROM knowledge_chunks WHERE deleted_at IS NULL").fetchall()
        fresh = reindex([(str(row[0]), str(row[1])) for row in rows], embedder)
        for chunk_id, vector in fresh:
            conn.execute(
                "UPDATE knowledge_chunks SET embedding = %(vector)s::vector WHERE id = %(id)s",
                {"id": chunk_id, "vector": _literal(vector)},
            )
        conn.commit()


def _literal(vector: list[float]) -> str:
    return "[" + ",".join(f"{value:.6f}" for value in vector) + "]"


if __name__ == "__main__":
    main()
