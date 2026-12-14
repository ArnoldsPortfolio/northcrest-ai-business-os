"""Platform admin seed account. The password is never stored in this file."""

import os
from collections.abc import Mapping
from dataclasses import dataclass

EMAIL = "admin@test.com"
_FULL_NAME = "Platform Admin"


@dataclass(frozen=True)
class PlatformAdminAccount:
    email: str
    full_name: str
    password: str

    EMAIL = EMAIL

    @classmethod
    def from_environ(cls, environ: Mapping[str, str] | None = None) -> "PlatformAdminAccount":
        env = os.environ if environ is None else environ
        password = env.get("PLATFORM_ADMIN_PASSWORD", "").strip()
        if not password:
            raise RuntimeError(
                "PLATFORM_ADMIN_PASSWORD is required to seed the platform admin. "
                "Set it in the environment. Do not commit a value."
            )
        return cls(email=EMAIL, full_name=_FULL_NAME, password=password)
