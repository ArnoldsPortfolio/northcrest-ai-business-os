"""Schema files must not contain login password literals."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_LITERAL = re.compile(r"""(?i)\bpassword\s+(['"])[^'"]+\1""")
_FORBIDDEN = (
    "PASSWORD 'northcrest_platform'",
    "PASSWORD 'northcrest_app'",
    "PASSWORD 'northcrest_worker'",
    'PASSWORD "northcrest_platform"',
)


def test_migrations_and_init_sql_have_no_password_literals() -> None:
    files = _sql_sources()
    offenders: list[str] = []
    for path in files:
        text = path.read_text(encoding="utf-8")
        if _LITERAL.search(text) or any(secret in text for secret in _FORBIDDEN):
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []


def test_platform_role_revision_is_unchanged_and_reads_the_env() -> None:
    text = (ROOT / "alembic/versions/0011_workflow_modules.py").read_text(encoding="utf-8")
    assert 'revision = "0011_workflow_modules"' in text
    assert 'down_revision = "0010_workflow_step_settings"' in text
    assert "NORTHCREST_PLATFORM_DB_PASSWORD" in text
    assert "LOGIN NOSUPERUSER NOBYPASSRLS" in text


def test_init_sql_uses_psql_variables() -> None:
    text = (ROOT / "infra/docker/init-roles.sql").read_text(encoding="utf-8")
    assert ":'app_password'" in text
    assert ":'worker_password'" in text
    assert ":'platform_password'" in text
    assert "NOSUPERUSER NOBYPASSRLS" in text


def _sql_sources() -> list[Path]:
    versions = ROOT / "alembic" / "versions"
    sources = [path for path in versions.iterdir() if path.suffix in {".py", ".sql"}]
    sources.append(ROOT / "infra/docker/init-roles.sql")
    sources.append(ROOT / "infra/docker/init-roles.sh")
    return sources
