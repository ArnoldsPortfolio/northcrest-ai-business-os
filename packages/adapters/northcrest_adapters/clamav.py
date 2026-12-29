"""Virus check for files people upload, through a ClamAV daemon (clamd) over TCP. No file leaves our own network."""

import os
import socket
import struct
from dataclasses import dataclass

CHUNK = 64 * 1024


@dataclass(frozen=True)
class ScanResult:
    status: str  # "clean", "infected" or "error"
    detail: str = ""


class ClamScanner:
    """Sends the bytes with clamd's INSTREAM command. Anything that is not a clear OK counts as not clean."""

    def __init__(self, host: str, port: int = 3310, timeout: float = 30.0) -> None:
        self._host = host
        self._port = port
        self._timeout = timeout

    @classmethod
    def from_env(cls) -> "ClamScanner | None":
        host = os.environ.get("CLAMAV_HOST", "").strip()
        if not host:
            return None
        try:
            port = int(os.environ.get("CLAMAV_PORT", "3310") or 3310)
        except ValueError:
            port = 3310
        return cls(host, port)

    def scan(self, data: bytes) -> ScanResult:
        try:
            with socket.create_connection((self._host, self._port), timeout=self._timeout) as sock:
                sock.settimeout(self._timeout)
                sock.sendall(b"zINSTREAM\0")
                for start in range(0, len(data), CHUNK):
                    block = data[start : start + CHUNK]
                    sock.sendall(struct.pack(">I", len(block)) + block)
                sock.sendall(struct.pack(">I", 0))
                reply = _read_reply(sock)
        except (OSError, TimeoutError) as exc:
            return ScanResult("error", f"scanner unreachable: {type(exc).__name__}")
        return parse_reply(reply)


def parse_reply(reply: str) -> ScanResult:
    text = reply.strip("\0\n ")
    if text.endswith("FOUND"):
        signature = text.removeprefix("stream:").removesuffix("FOUND").strip()
        return ScanResult("infected", signature)
    if text.endswith("OK"):
        return ScanResult("clean")
    return ScanResult("error", text[:120] or "no answer from the scanner")


def _read_reply(sock: socket.socket) -> str:
    parts: list[bytes] = []
    while True:
        block = sock.recv(4096)
        if not block:
            break
        parts.append(block)
        if b"\0" in block or b"\n" in block:
            break
    return b"".join(parts).decode("utf-8", errors="replace")
