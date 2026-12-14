"""The API listens on 0.0.0.0 and PORT, after migrations and seed."""

import subprocess
from pathlib import Path

import pytest
from northcrest_api.serve import DEFAULT_PORT, bind_host, bind_port

ROOT = Path(__file__).resolve().parents[1]


def test_port_defaults_to_8000_when_unset() -> None:
    assert bind_port({}) == DEFAULT_PORT == 8000


def test_port_reads_the_environment() -> None:
    assert bind_port({"PORT": "4321"}) == 4321
    assert bind_port({"PORT": "  9100  "}) == 9100


def test_port_rejects_a_non_port() -> None:
    with pytest.raises(RuntimeError, match="PORT"):
        bind_port({"PORT": "http"})
    with pytest.raises(RuntimeError, match="PORT"):
        bind_port({"PORT": "0"})


def test_bind_host_is_all_interfaces() -> None:
    assert bind_host() == "0.0.0.0"


def test_start_script_migrates_then_seeds_then_binds() -> None:
    script = (ROOT / "infra/docker/start-api.sh").read_text(encoding="utf-8")
    dockerfile = (ROOT / "infra/docker/Dockerfile.api").read_text(encoding="utf-8")
    upgrade = script.index("alembic upgrade head")
    seed = script.index("python -m northcrest_db.seed")
    serve = script.index("uvicorn northcrest_api.main:app")
    assert upgrade < seed < serve
    assert "bind_host()" in script
    assert '--host "$host"' in script
    assert "bind_port()" in script
    assert '--port "$port"' in script
    assert "--port 8000" not in script
    assert "--port 8000" not in dockerfile
    assert 'CMD ["/app/start-api.sh"]' in dockerfile
    subprocess.run(["sh", "-n", str(ROOT / "infra/docker/start-api.sh")], check=True)
