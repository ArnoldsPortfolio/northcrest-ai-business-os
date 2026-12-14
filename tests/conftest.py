"""Local defaults for the suite. Values match .env.example. They are not production secrets."""

import os

os.environ.setdefault("DATABASE_URL_PLATFORM", "postgresql://northcrest_platform:northcrest_platform@localhost:5432/northcrest")
