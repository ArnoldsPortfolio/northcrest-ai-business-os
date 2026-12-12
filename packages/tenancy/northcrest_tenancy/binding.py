"""Tenant id comes from the trusted session, never from a payload."""

from dataclasses import dataclass


@dataclass(frozen=True)
class TrustedTenant:
    tenant_id: str
    user_id: str
    role: str
    full_name: str


def bind_staff(*, tenant_id: str, user_id: str, role: str, full_name: str) -> TrustedTenant:
    return TrustedTenant(
        tenant_id=tenant_id,
        user_id=user_id,
        role=role,
        full_name=full_name,
    )


def reject_body_tenant(body: dict | None, trusted: TrustedTenant) -> str:
    """Ignore any tenant id the client sent. Return the session tenant."""
    _ = body
    return trusted.tenant_id
