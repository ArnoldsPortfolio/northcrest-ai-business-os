"""Option A. The assistant calls outside MCP servers. Writes stay suggestions."""

import base64
import hashlib
import hmac
import os
from dataclasses import dataclass

SERVERS = ("quickbooks", "jobber", "google_calendar", "notion", "stripe", "slack")

# Money moves and Slack posts need a click. Other writes do too.
WRITE_TOOLS = {
    "quickbooks": frozenset({"create_payment", "create_bill"}),
    "jobber": frozenset({"create_job"}),
    "google_calendar": frozenset({"create_event"}),
    "notion": frozenset({"update_page"}),
    "stripe": frozenset({"charge", "refund", "payout"}),
    "slack": frozenset({"post_message"}),
}


class TokenKeyMissing(Exception):
    """Refuse to store a token in plaintext."""


@dataclass(frozen=True)
class SealedToken:
    tenant_id: str
    server: str
    ciphertext: str


class TokenBox:
    """Hash-CTR plus HMAC. The key comes from the caller, never from git."""

    def seal(self, tenant_id: str, server: str, token: str, key: str) -> SealedToken:
        if not str(key).strip():
            raise TokenKeyMissing()
        raw_key = hashlib.sha256(key.encode()).digest()
        nonce = os.urandom(16)
        data = token.encode()
        cipher = bytes(left ^ right for left, right in zip(data, _stream(raw_key, nonce, len(data)), strict=True))
        mac = hmac.new(raw_key, nonce + cipher, hashlib.sha256).digest()
        packed = base64.b64encode(nonce + mac + cipher).decode()
        return SealedToken(tenant_id, server, packed)

    def open(self, sealed: SealedToken, key: str) -> str:
        raw_key = hashlib.sha256(key.encode()).digest()
        packed = base64.b64decode(sealed.ciphertext)
        nonce, mac, cipher = packed[:16], packed[16:48], packed[48:]
        expected = hmac.new(raw_key, nonce + cipher, hashlib.sha256).digest()
        if not hmac.compare_digest(mac, expected):
            raise TokenKeyMissing()
        data = bytes(left ^ right for left, right in zip(cipher, _stream(raw_key, nonce, len(cipher)), strict=True))
        return data.decode()


class McpClientPort:
    """Reads run. A write becomes a suggestion. The server list is configuration."""

    def __init__(self, servers: tuple[str, ...] = SERVERS) -> None:
        self._servers = tuple(servers)

    def request(self, server: str, tool: str) -> dict:
        if server not in self._servers:
            return {"configured": False, "server": server, "applied": False}
        if tool in WRITE_TOOLS.get(server, frozenset()):
            return {"configured": True, "suggestion": True, "applied": False, "server": server, "tool": tool}
        return {"configured": True, "suggestion": False, "applied": False, "mocked": True, "server": server, "tool": tool}


def _stream(key: bytes, nonce: bytes, size: int) -> bytes:
    out = b""
    counter = 0
    while len(out) < size:
        block = hashlib.sha256(key + nonce + counter.to_bytes(4, "big")).digest()
        out += block
        counter += 1
    return out[:size]
