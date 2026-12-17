"""Small shared helpers for the OAuth connectors. Error text never includes a token, secret or response body."""

import httpx


class ConnectorError(Exception):
    """A connector call failed. Safe to show a person."""


def post_form(url: str, data: dict, name: str, auth: tuple[str, str] | None = None, headers: dict | None = None) -> dict:
    try:
        response = httpx.post(url, data=data, auth=auth, headers=headers, timeout=20)
    except httpx.HTTPError as exc:
        raise ConnectorError(f"{name} could not be reached. Try again in a minute.") from exc
    if response.status_code != 200:
        raise ConnectorError(f"{name} did not accept the sign-in. Connect again.")
    return response.json()


def get_json(url: str, name: str, token: str, params: dict | None = None, headers: dict | None = None) -> dict:
    try:
        response = httpx.get(url, params=params, headers={"Authorization": f"Bearer {token}", "Accept": "application/json", **(headers or {})}, timeout=30)
    except httpx.HTTPError as exc:
        raise ConnectorError(f"{name} could not be reached. Try again in a minute.") from exc
    if response.status_code == 401:
        raise ConnectorError(f"{name} sign-in expired. Connect again.")
    if response.status_code != 200:
        raise ConnectorError(f"{name} could not give us the records.")
    return response.json()


def post_json(url: str, name: str, token: str, body: dict, headers: dict | None = None) -> dict:
    try:
        response = httpx.post(url, json=body, headers={"Authorization": f"Bearer {token}", "Accept": "application/json", **(headers or {})}, timeout=30)
    except httpx.HTTPError as exc:
        raise ConnectorError(f"{name} could not be reached. Try again in a minute.") from exc
    if response.status_code == 401:
        raise ConnectorError(f"{name} sign-in expired. Connect again.")
    if response.status_code not in (200, 201):
        raise ConnectorError(f"{name} did not accept that.")
    return response.json()
