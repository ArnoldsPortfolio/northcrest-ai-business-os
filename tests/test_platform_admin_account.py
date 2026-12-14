"""The platform admin email is fixed. The password is only the environment."""

from pathlib import Path

import pytest
from northcrest_db.platform_admin import EMAIL, PlatformAdminAccount

ROOT = Path(__file__).resolve().parents[1]


def test_email_is_admin_at_test_com() -> None:
    assert EMAIL == "admin@test.com"
    assert PlatformAdminAccount.EMAIL == "admin@test.com"


def test_missing_password_is_refused() -> None:
    with pytest.raises(RuntimeError, match="PLATFORM_ADMIN_PASSWORD"):
        PlatformAdminAccount.from_environ({})
    with pytest.raises(RuntimeError, match="PLATFORM_ADMIN_PASSWORD"):
        PlatformAdminAccount.from_environ({"PLATFORM_ADMIN_PASSWORD": "   "})


def test_password_is_read_from_the_environment() -> None:
    account = PlatformAdminAccount.from_environ({"PLATFORM_ADMIN_PASSWORD": "from-the-env"})
    assert account.email == "admin@test.com"
    assert account.full_name == "Platform Admin"
    assert account.password == "from-the-env"


def test_the_password_is_not_written_in_the_seed_source() -> None:
    source = (ROOT / "packages/db/northcrest_db/platform_admin.py").read_text(encoding="utf-8")
    seed = (ROOT / "packages/db/northcrest_db/seed.py").read_text(encoding="utf-8")
    assert "devon.cho" not in seed
    assert "from-the-env" not in source
    assert "PLATFORM_ADMIN_PASSWORD" in source
    assert "PlatformAdminAccount" in seed
