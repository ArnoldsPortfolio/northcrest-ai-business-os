"""POST to Stripe's form API with a caller-supplied Idempotency-Key. The secret stays in the header."""

from __future__ import annotations

import httpx

_API = "https://api.stripe.com"


class StripeError(Exception):
    """A Stripe call failed. The text never includes a key."""


class StripeIdempotencyConflict(StripeError):
    """The same key was reused with different parameters. Do not mint a new key until the first outcome is known."""


def stripe_get(secret_key: str, path: str) -> dict:
    """Read one Stripe object. GET is already idempotent, so no key is sent."""
    try:
        response = httpx.get(
            f"{_API}{path}",
            headers={"Authorization": f"Bearer {secret_key}"},
            timeout=20,
        )
    except httpx.HTTPError as exc:
        raise StripeError("Stripe could not be reached. Try again in a minute.") from exc
    body = _json_body(response)
    if response.status_code == 200:
        return body
    raise _failure(response.status_code, body)


def stripe_post(secret_key: str, path: str, form: dict[str, str], idempotency_key: str) -> dict:
    """Create or retry one Stripe object. The key must already identify the logical action."""
    if not idempotency_key or len(idempotency_key) > 255:
        raise StripeError("Stripe request is missing a usable idempotency key.")
    try:
        response = httpx.post(
            f"{_API}{path}",
            data=form,
            headers={"Authorization": f"Bearer {secret_key}", "Idempotency-Key": idempotency_key},
            timeout=20,
        )
    except httpx.HTTPError as exc:
        raise StripeError("Stripe could not be reached. Try again in a minute.") from exc
    body = _json_body(response)
    if response.status_code == 200:
        return body
    raise _failure(response.status_code, body)


def _json_body(response: httpx.Response) -> dict:
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def _failure(status: int, body: dict) -> StripeError:
    error = body.get("error") if isinstance(body.get("error"), dict) else {}
    kind = str(error.get("type") or "")
    if status == 409 or kind == "idempotency_error":
        return StripeIdempotencyConflict("Stripe refused a retry whose details did not match the first request.")
    if status >= 500:
        return StripeError("Stripe could not finish the request. Try again in a minute.")
    return StripeError("Stripe did not accept the request.")
