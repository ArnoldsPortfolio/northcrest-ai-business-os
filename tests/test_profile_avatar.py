"""Personal profile photos: type checks, size, replacement, removal, and tenant isolation."""

import os

import psycopg
import pytest
from fastapi.testclient import TestClient
from northcrest_db.session import tenant_connection
from northcrest_team.avatars import AvatarImage, AvatarRejected
from psycopg.rows import dict_row

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402

APP = os.environ["DATABASE_URL"]
MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
OWNER = "jordan.hale@summitpeak.example"
TECHNICIAN = "riley.brooks@summitpeak.example"
OTHER = "taylor.ortiz@redmesa.example"
PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000a49444154789c63000100000500010d0a2db40000000049454e44ae426082")
JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"
WEBP = b"RIFF" + (4).to_bytes(4, "little") + b"WEBP"


def test_image_rules_reject_the_wrong_type_and_an_oversized_file() -> None:
    images = AvatarImage()
    assert images.checked("image/png", PNG) == "image/png"
    assert images.checked("image/jpg", JPEG) == "image/jpeg"
    assert images.checked("image/webp; charset=binary", WEBP) == "image/webp"
    with pytest.raises(AvatarRejected, match="not a JPEG"):
        images.checked("image/jpeg", PNG)
    with pytest.raises(AvatarRejected, match="Use a JPEG") as gif:
        images.checked("image/gif", b"GIF89a")
    assert gif.value.status == 400
    with pytest.raises(AvatarRejected, match="5 MB") as huge:
        images.checked("image/png", PNG + b"\x00" * AvatarImage.MAX_BYTES)
    assert huge.value.status == 413
    with pytest.raises(AvatarRejected, match="Choose"):
        images.checked("image/png", b"")


def test_upload_requires_a_session() -> None:
    guest = TestClient(app)
    assert guest.put("/v1/account/avatar", files=_file(PNG, "image/png")).status_code == 401
    assert guest.get("/v1/account/avatar").status_code == 401
    assert guest.delete("/v1/account/avatar").status_code == 401


def test_owner_can_replace_and_remove_their_own_photo() -> None:
    owner = _login(OWNER)
    saved = _upload(owner, PNG, "image/png", "photo.png")
    me = owner.get("/v1/me").json()
    assert me["avatar_url"] == saved["avatar_url"]
    assert saved["avatar_url"].startswith("/v1/account/avatar?v=")
    photo = owner.get("/v1/account/avatar")
    assert photo.status_code == 200
    assert photo.content == PNG
    assert photo.headers["content-type"].startswith("image/png")
    assert photo.headers["cache-control"] == "private, max-age=86400"
    assert photo.headers["x-content-type-options"] == "nosniff"
    user_id = _user_id(OWNER)
    listed = next(row for row in owner.get("/v1/team").json()["members"] if row["id"] == user_id)
    assert listed["avatar_url"].startswith(f"/v1/team/members/{user_id}/avatar?v=")
    assert owner.get(listed["avatar_url"]).content == PNG
    people = owner.get("/v1/team/channels").json()["people"]
    assert next(row for row in people if row["id"] == user_id)["avatar_url"] == listed["avatar_url"]

    replaced = _upload(owner, JPEG, "image/jpeg", "photo.jpg")
    assert replaced["avatar_url"] != saved["avatar_url"]
    assert owner.get("/v1/account/avatar").content == JPEG
    assert owner.get("/v1/account/avatar").headers["content-type"].startswith("image/jpeg")
    spoofed = owner.put("/v1/account/avatar", files=_file(PNG, "image/jpeg", "fake.jpg"))
    assert spoofed.status_code == 400
    assert owner.get("/v1/account/avatar").content == JPEG
    assert owner.put("/v1/account/avatar", files=_file(b"GIF89a", "image/gif", "anim.gif")).status_code == 400
    assert owner.put("/v1/account/avatar", files=_file(b"", "image/png", "empty.png")).status_code == 400
    too_big = b"\xff\xd8\xff" + b"\x00" * AvatarImage.MAX_BYTES
    assert owner.put("/v1/account/avatar", files=_file(too_big, "image/jpeg", "big.jpg")).status_code == 413
    assert owner.get("/v1/account/avatar").content == JPEG

    webp = _upload(owner, WEBP, "image/webp", "photo.webp")
    assert owner.get(webp["avatar_url"]).headers["content-type"].startswith("image/webp")
    removed = owner.delete("/v1/account/avatar")
    assert removed.status_code == 200
    assert removed.json()["avatar_url"] is None
    assert owner.get("/v1/account/avatar").status_code == 404
    assert owner.get("/v1/me").json()["avatar_url"] is None
    assert next(row for row in owner.get("/v1/team").json()["members"] if row["id"] == user_id)["avatar_url"] is None
    _logged_without_bytes(len(WEBP))


def test_a_person_cannot_change_or_read_another_companys_photo() -> None:
    owner = _login(OWNER)
    _upload(owner, PNG, "image/png", "photo.png")
    owner_id = _user_id(OWNER)
    member_url = f"/v1/team/members/{owner_id}/avatar"
    tech = _login(TECHNICIAN)
    assert tech.get(member_url).content == PNG
    _upload(tech, JPEG, "image/jpeg", "photo.jpg", extra={"user_id": owner_id})
    assert owner.get("/v1/account/avatar").content == PNG
    assert tech.get("/v1/account/avatar").content == JPEG
    other = _login(OTHER)
    assert other.get(member_url).status_code == 404
    assert other.get(f"/v1/team/members/{owner_id}/avatar?v=1").status_code == 404
    _upload(other, WEBP, "image/webp", "photo.webp")
    assert owner.get("/v1/account/avatar").content == PNG
    assert other.get("/v1/account/avatar").content == WEBP
    summit = owner.get("/v1/me").json()["tenant_id"]
    red = other.get("/v1/me").json()["tenant_id"]
    assert _visible_ids(summit) == {owner_id, _user_id(TECHNICIAN)}
    assert _visible_ids(red) == {_user_id(OTHER)}
    assert other.get("/v1/team/members/not-a-uuid/avatar").status_code == 404


@pytest.fixture(autouse=True)
def _clear_photos() -> None:
    yield
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        conn.execute("DELETE FROM user_avatars")
        conn.execute("DELETE FROM action_log WHERE tool IN ('replace_profile_avatar', 'remove_profile_avatar')")


def _login(email: str) -> TestClient:
    client = TestClient(app)
    response = client.post("/v1/session/login", json={"email": email, "password": "summit-peak-demo"})
    assert response.status_code == 200, response.text
    return client


def _upload(client: TestClient, data: bytes, content_type: str, name: str, extra: dict | None = None) -> dict:
    response = client.put("/v1/account/avatar", files=_file(data, content_type, name), data=extra or {})
    assert response.status_code == 200, response.text
    return response.json()


def _file(data: bytes, content_type: str, name: str = "photo.bin") -> dict:
    return {"file": (name, data, content_type)}


def _user_id(email: str) -> str:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT id::text AS id FROM users WHERE lower(email) = lower(%s)", (email,)).fetchone()
    assert row is not None
    return row["id"]


def _visible_ids(tenant_id: str) -> set[str]:
    with tenant_connection(APP, tenant_id) as conn:
        rows = conn.execute("SELECT user_id::text AS id FROM user_avatars").fetchall()
    return {row["id"] for row in rows}


def _logged_without_bytes(size: int) -> None:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute(
            """
            SELECT args, summary FROM action_log
            WHERE tool = 'replace_profile_avatar'
            ORDER BY created_at DESC
            LIMIT 1
            """
        ).fetchone()
    assert row["summary"] == "Updated own profile photo"
    assert row["args"] == {"bytes": size}
    assert "image" not in row["args"]
