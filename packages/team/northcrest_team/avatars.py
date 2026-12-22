"""Rules for one person's profile photo. Company logos are not accepted here."""

import re
from typing import Protocol

_SAFE_ID = re.compile(r"[0-9a-fA-F-]{32,36}")


class AvatarRejected(Exception):
    def __init__(self, detail: str, status: int = 400) -> None:
        super().__init__(detail)
        self.status = status


class AvatarRecords(Protocol):
    def save(self, user_id: str, content_type: str, image: bytes) -> object | None: ...

    def clear(self, user_id: str) -> None: ...

    def read(self, user_id: str) -> tuple[bytes, str] | None: ...


class AvatarImage:
    """A JPEG, PNG, or WebP no larger than 5 MB. The bytes must match the declared type."""

    MAX_BYTES = 5 * 1024 * 1024
    _CANONICAL = {
        "image/jpeg": "image/jpeg",
        "image/jpg": "image/jpeg",
        "image/pjpeg": "image/jpeg",
        "image/png": "image/png",
        "image/x-png": "image/png",
        "image/webp": "image/webp",
    }

    def checked(self, declared: str, data: bytes) -> str:
        self._size(data)
        kind = self._declared(declared)
        if kind != self._sniff(data):
            raise AvatarRejected("That file is not a JPEG, PNG, or WebP image.")
        return kind

    def _size(self, data: bytes) -> None:
        if not data:
            raise AvatarRejected("Choose a JPEG, PNG, or WebP image.")
        if len(data) > self.MAX_BYTES:
            raise AvatarRejected("Profile photos need to be 5 MB or smaller.", status=413)

    def _declared(self, declared: str) -> str:
        raw = (declared or "").split(";", 1)[0].strip().lower()
        kind = self._CANONICAL.get(raw)
        if kind is None:
            raise AvatarRejected("Use a JPEG, PNG, or WebP image.")
        return kind

    def _sniff(self, data: bytes) -> str:
        if data.startswith(b"\xff\xd8\xff"):
            return "image/jpeg"
        if data.startswith(b"\x89PNG\r\n\x1a\n"):
            return "image/png"
        if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            return "image/webp"
        return ""


class ProfileAvatars:
    """Save, replace, remove, and read the signed-in person's photo."""

    def __init__(self, images: AvatarImage | None = None) -> None:
        self._images = images or AvatarImage()

    def replace(self, user_id: str, declared: str, data: bytes, store: AvatarRecords) -> dict:
        kind = self._images.checked(declared, data)
        stamp = store.save(user_id, kind, data)
        if stamp is None:
            raise AvatarRejected("That profile was not found.", status=404)
        return {"avatar_url": own_avatar_url(stamp)}

    def remove(self, user_id: str, store: AvatarRecords) -> dict:
        store.clear(user_id)
        return {"avatar_url": None}

    def bytes_for(self, user_id: str, store: AvatarRecords) -> tuple[bytes, str]:
        found = store.read(user_id)
        if found is None:
            raise AvatarRejected("No profile photo is saved.", status=404)
        return found


def own_avatar_url(updated_at: object) -> str | None:
    if updated_at is None:
        return None
    return f"/v1/account/avatar?v={_millis(updated_at)}"


def member_avatar_url(user_id: str, updated_at: object) -> str | None:
    if updated_at is None or _SAFE_ID.fullmatch(user_id) is None:
        return None
    return f"/v1/team/members/{user_id}/avatar?v={_millis(updated_at)}"


def _millis(updated_at: object) -> int:
    stamp = getattr(updated_at, "timestamp", None)
    if callable(stamp):
        return int(stamp() * 1000)
    return int(updated_at)  # type: ignore[arg-type]
