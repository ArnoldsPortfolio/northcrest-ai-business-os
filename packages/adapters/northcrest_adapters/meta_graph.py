"""Meta (Facebook and Instagram) lead ads: webhook checks and the call that fetches one lead. Standard library only."""

import hashlib
import hmac
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

_TIMEOUT_SECONDS = 15
_GRAPH = "https://graph.facebook.com/v19.0"


class MetaError(Exception):
    """The lead could not be fetched. The message is safe to show: it never holds a token."""


@dataclass(frozen=True)
class MetaConfig:
    app_secret: str
    verify_token: str
    page_token: str

    @classmethod
    def from_env(cls) -> "MetaConfig | None":
        secret = os.environ.get("META_APP_SECRET", "").strip()
        verify = os.environ.get("META_VERIFY_TOKEN", "").strip()
        token = os.environ.get("META_PAGE_ACCESS_TOKEN", "").strip()
        return cls(secret, verify, token) if secret and verify and token else None


def valid_meta_signature(app_secret: str, body: bytes, header: str) -> bool:
    """Meta signs the raw request body with the app secret: `X-Hub-Signature-256: sha256=<hex>`."""
    if not app_secret or not header.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header[len("sha256=") :].strip())


def parse_leadgen(payload: dict) -> list[dict]:
    """The webhook carries only ids. Return one {page_id, leadgen_id, form_id, ad_id, created_time} per lead."""
    found: list[dict] = []
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            if change.get("field") != "leadgen" or not value.get("leadgen_id"):
                continue
            found.append(
                {
                    "page_id": str(value.get("page_id") or entry.get("id") or ""),
                    "leadgen_id": str(value["leadgen_id"]),
                    "form_id": str(value.get("form_id") or ""),
                    "ad_id": str(value.get("ad_id") or ""),
                    "created_time": value.get("created_time"),
                }
            )
    return found


def fetch_lead(config: MetaConfig, leadgen_id: str) -> dict:
    proof = hmac.new(config.app_secret.encode(), config.page_token.encode(), hashlib.sha256).hexdigest()
    query = urllib.parse.urlencode({"access_token": config.page_token, "appsecret_proof": proof})
    url = f"{_GRAPH}/{urllib.parse.quote(leadgen_id, safe='')}?{query}"
    try:
        with urllib.request.urlopen(url, timeout=_TIMEOUT_SECONDS) as response:  # noqa: S310
            data = json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        raise MetaError(f"Meta refused the request ({exc.code}). Check the page access token and its permissions.") from None
    except (urllib.error.URLError, TimeoutError, ValueError):
        raise MetaError("Meta could not be reached.") from None
    if not isinstance(data, dict):
        raise MetaError("Meta sent an answer that was not a lead.")
    return data
