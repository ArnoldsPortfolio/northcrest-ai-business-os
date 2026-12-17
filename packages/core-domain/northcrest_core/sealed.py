"""Encrypt a stored token. The key comes from CONNECTOR_SECRET, never from the database."""

import base64
import hashlib
import os

from cryptography.fernet import Fernet, InvalidToken


class SealError(Exception):
    """The secret is missing or the stored value cannot be read."""


def sealing_ready() -> bool:
    return len(os.environ.get("CONNECTOR_SECRET", "")) >= 16


def _box() -> Fernet:
    secret = os.environ.get("CONNECTOR_SECRET", "")
    if len(secret) < 16:
        raise SealError("CONNECTOR_SECRET is not set, so connections cannot be stored safely")
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()))


def seal(text: str) -> str:
    return _box().encrypt(text.encode()).decode()


def unseal(text: str) -> str:
    try:
        return _box().decrypt(text.encode()).decode()
    except InvalidToken as exc:
        raise SealError("A stored connection could not be read. Connect it again.") from exc
