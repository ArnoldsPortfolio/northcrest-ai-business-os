"""Suite defaults. Docs stay off. The platform URL matches .env.example and is not a production secret."""

import os

os.environ["ENABLE_API_DOCS"] = "false"
os.environ.setdefault(
    "DATABASE_URL_PLATFORM",
    "postgresql://northcrest_platform:northcrest_platform@localhost:5432/northcrest",
)
