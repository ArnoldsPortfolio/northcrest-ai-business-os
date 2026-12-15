"""Single-use invitation tokens. Only the hash is stored."""

import hashlib
import secrets


class InviteTokens:
    def issue(self) -> str:
        return secrets.token_urlsafe(32)

    def digest(self, token: str) -> str:
        return hashlib.sha256(token.strip().encode()).hexdigest()
