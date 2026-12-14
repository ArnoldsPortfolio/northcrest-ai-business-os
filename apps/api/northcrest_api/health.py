"""Public health payload. No hosting or database details."""

import os
from dataclasses import dataclass

_DEV_VERSION = "dev"


@dataclass(frozen=True)
class HealthStatus:
    version: str

    def payload(self) -> dict[str, bool | str]:
        return {"ok": True, "version": self.version}


class HealthStatusFactory:
    def from_environ(self) -> HealthStatus:
        version = os.environ.get("NORTHCREST_VERSION", "").strip()
        if version:
            return HealthStatus(version)
        commit = self._commit()
        if commit:
            return HealthStatus(commit)
        return HealthStatus(_DEV_VERSION)

    def _commit(self) -> str:
        named = os.environ.get("NORTHCREST_COMMIT", "").strip()
        if named:
            return named
        return os.environ.get("RAILWAY_GIT_COMMIT_SHA", "").strip()
