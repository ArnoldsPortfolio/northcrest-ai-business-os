"""OpenAPI pages. Off unless a local env opts in."""

import os
from dataclasses import dataclass

_LOCAL_ENVS = frozenset({"local", "dev", "development"})
_TRUE = frozenset({"1", "true", "yes", "on"})


def _is_true(raw: str) -> bool:
    return raw.strip().lower() in _TRUE


@dataclass(frozen=True)
class ApiDocsUrls:
    docs_url: str | None
    redoc_url: str | None
    openapi_url: str | None


@dataclass(frozen=True)
class ApiDocsPolicy:
    env: str
    enabled: bool

    def exposed(self) -> bool:
        if not self.enabled:
            return False
        return self.env.strip().lower() in _LOCAL_ENVS

    def urls(self) -> ApiDocsUrls:
        if not self.exposed():
            return ApiDocsUrls(None, None, None)
        return ApiDocsUrls("/docs", "/redoc", "/openapi.json")

    @classmethod
    def from_environ(cls) -> "ApiDocsPolicy":
        raw = os.environ.get("ENABLE_API_DOCS", "false")
        env = os.environ.get("NORTHCREST_ENV", "local")
        return cls(env=env, enabled=_is_true(raw))
