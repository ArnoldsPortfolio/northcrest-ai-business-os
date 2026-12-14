"""Platform role connection. The password is not stored in this repository."""

from collections.abc import Mapping

_LOCAL = "local"


def platform_database_url(env: str, environ: Mapping[str, str]) -> str:
    url = environ.get("DATABASE_URL_PLATFORM", "").strip()
    if url:
        return url
    raise RuntimeError(_missing_platform_url(env))


def _missing_platform_url(env: str) -> str:
    if env == _LOCAL:
        return (
            "DATABASE_URL_PLATFORM is required. "
            "Local development sets it from .env.example. "
            "There is no localhost fallback."
        )
    return (
        "DATABASE_URL_PLATFORM is required when NORTHCREST_ENV is not local. "
        "Set it in Railway variables for this environment. "
        "Rotate the northcrest_platform password with ALTER ROLE outside of git."
    )
