"""Apply Alembic migrations. The URL comes from DATABASE_URL_MIGRATE."""

import os
from pathlib import Path

from alembic import command
from alembic.config import Config


def upgrade(dsn: str | None = None) -> None:
    if dsn:
        os.environ["DATABASE_URL_MIGRATE"] = dsn
    if not os.environ.get("DATABASE_URL_MIGRATE"):
        raise RuntimeError("DATABASE_URL_MIGRATE is required")
    root = Path(__file__).resolve().parents[3]
    config = Config(str(root / "alembic.ini"))
    command.upgrade(config, "head")


if __name__ == "__main__":
    upgrade()
