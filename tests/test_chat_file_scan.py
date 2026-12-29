"""Virus check on chat files: a clean file is kept, an unsafe one is refused, and an unreachable scanner never lets a file through."""

import os
import socket
import struct
import sys
import threading
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient
from northcrest_adapters.clamav import ClamScanner, parse_reply
from psycopg.rows import dict_row

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
OWNER = "jordan.hale@summitpeak.example"
PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000a49444154789c63000100000500010d0a2db40000000049454e44ae426082")
EICAR = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"


class FakeClamd:
    """Speaks just enough of clamd's INSTREAM protocol. A file holding the EICAR test string is reported infected."""

    def __init__(self, reply: bytes | None = None) -> None:
        self.server = socket.socket()
        self.server.bind(("127.0.0.1", 0))
        self.server.listen(5)
        self.port = self.server.getsockname()[1]
        self.received: list[bytes] = []
        self.fixed = reply
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self) -> None:
        while True:
            try:
                conn, _ = self.server.accept()
            except OSError:
                return
            with conn:
                self._handle(conn)

    def _handle(self, conn: socket.socket) -> None:
        command = b""
        while not command.endswith(b"\0"):
            piece = conn.recv(1)
            if not piece:
                return
            command += piece
        assert command == b"zINSTREAM\0"
        body = b""
        while True:
            size = struct.unpack(">I", self._exactly(conn, 4))[0]
            if size == 0:
                break
            body += self._exactly(conn, size)
        self.received.append(body)
        if self.fixed is not None:
            conn.sendall(self.fixed)
        elif EICAR in body:
            conn.sendall(b"stream: Eicar-Test-Signature FOUND\0")
        else:
            conn.sendall(b"stream: OK\0")

    @staticmethod
    def _exactly(conn: socket.socket, count: int) -> bytes:
        data = b""
        while len(data) < count:
            piece = conn.recv(count - len(data))
            if not piece:
                raise ConnectionError
            data += piece
        return data

    def close(self) -> None:
        self.server.close()


def test_the_scanner_speaks_clamd_and_reads_its_answers() -> None:
    clamd = FakeClamd()
    try:
        scanner = ClamScanner("127.0.0.1", clamd.port, timeout=5)
        big = b"a" * (200 * 1024)
        assert scanner.scan(big).status == "clean"
        assert clamd.received[-1] == big
        found = scanner.scan(b"hello " + EICAR)
        assert (found.status, found.detail) == ("infected", "Eicar-Test-Signature")
    finally:
        clamd.close()
    assert ClamScanner("127.0.0.1", 1, timeout=1).scan(b"x").status == "error"
    assert parse_reply("stream: INSTREAM size limit exceeded. ERROR\0").status == "error"
    assert parse_reply("").status == "error"
    assert parse_reply("stream: OK\0").status == "clean"


def test_a_clean_file_is_kept_and_marked_clean(monkeypatch: pytest.MonkeyPatch) -> None:
    clamd = FakeClamd()
    try:
        _point_at(monkeypatch, clamd)
        saved = _login().post("/v1/assistant/attachments", files={"file": ("roof.png", PNG, "image/png")})
        assert saved.status_code == 200, saved.text
        assert _status(saved.json()["id"]) == "clean"
    finally:
        clamd.close()


def test_an_unsafe_file_is_refused_and_nothing_is_stored(monkeypatch: pytest.MonkeyPatch) -> None:
    clamd = FakeClamd()
    try:
        _point_at(monkeypatch, clamd)
        owner = _login()
        blocked = owner.post("/v1/assistant/attachments", files={"file": ("notes.txt", b"hello " + EICAR, "text/plain")})
        assert blocked.status_code == 422
        assert blocked.json()["detail"] == "That file was blocked because it looks unsafe."
        assert "Eicar" not in blocked.text
        assert _count() == 0
        with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
            row = conn.execute("SELECT args FROM action_log WHERE tool = 'block_chat_file' ORDER BY created_at DESC LIMIT 1").fetchone()
        assert row["args"] == {"file": "notes.txt", "signature": "Eicar-Test-Signature"}
    finally:
        clamd.close()


def test_a_scanner_that_cannot_answer_never_lets_a_file_through(monkeypatch: pytest.MonkeyPatch) -> None:
    clamd = FakeClamd(reply=b"stream: INSTREAM size limit exceeded. ERROR\0")
    try:
        _point_at(monkeypatch, clamd)
        broken = _login().post("/v1/assistant/attachments", files={"file": ("roof.png", PNG, "image/png")})
        assert broken.status_code == 503
        assert "could not check" in broken.json()["detail"]
    finally:
        clamd.close()
    monkeypatch.setenv("CLAMAV_HOST", "127.0.0.1")
    monkeypatch.setenv("CLAMAV_PORT", "1")
    down = _login().post("/v1/assistant/attachments", files={"file": ("roof.png", PNG, "image/png")})
    assert down.status_code == 503
    assert _count() == 0


def test_without_a_scanner_staging_and_production_refuse_files_unless_told_otherwise(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CLAMAV_HOST", raising=False)
    owner = _login()
    ok = owner.post("/v1/assistant/attachments", files={"file": ("roof.png", PNG, "image/png")})
    assert ok.status_code == 200 and _status(ok.json()["id"]) == "unscanned"
    monkeypatch.setenv("NORTHCREST_ENV", "staging")
    refused = owner.post("/v1/assistant/attachments", files={"file": ("roof.png", PNG, "image/png")})
    assert refused.status_code == 503 and "not set up" in refused.json()["detail"]
    monkeypatch.setenv("CHAT_FILES_ALLOW_UNSCANNED", "1")
    assert owner.post("/v1/assistant/attachments", files={"file": ("roof.png", PNG, "image/png")}).status_code == 200


@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("CLAMAV_HOST", raising=False)
    monkeypatch.delenv("CHAT_FILES_ALLOW_UNSCANNED", raising=False)
    yield
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        conn.execute("DELETE FROM chat_attachments")
        conn.execute("DELETE FROM action_log WHERE tool = 'block_chat_file'")


def _point_at(monkeypatch: pytest.MonkeyPatch, clamd: FakeClamd) -> None:
    monkeypatch.setenv("CLAMAV_HOST", "127.0.0.1")
    monkeypatch.setenv("CLAMAV_PORT", str(clamd.port))


def _login() -> TestClient:
    client = TestClient(app)
    response = client.post("/v1/session/login", json={"email": OWNER, "password": StaffLogin().password_for(OWNER)})
    assert response.status_code == 200, response.text
    return client


def _status(attachment_id: str) -> str:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        return conn.execute("SELECT scan_status FROM chat_attachments WHERE id = %s", (attachment_id,)).fetchone()["scan_status"]


def _count() -> int:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        return conn.execute("SELECT count(*) AS n FROM chat_attachments").fetchone()["n"]
