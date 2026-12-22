"""Tenant service-area check. Unknown stays unknown and is never guessed."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from northcrest_sales.receptionist.company import CompanySettings

OPERATOR_MESSAGES: dict[str, str] = {
    "in_area": "The caller's ZIP is in this company's service area.",
    "out_of_area": "The caller's ZIP is outside this company's service area.",
    "unknown_zip": "The ZIP is missing or not a usable service-area ZIP, so the area stays unknown.",
    "no_zips": "This company has no service ZIPs configured, so the area stays unknown.",
    "lookup_failed": "The service-area lookup failed, so the area stays unknown.",
    "missing_tenant": "The session has no tenant id, so the area stays unknown.",
}


@dataclass(frozen=True)
class AreaResult:
    """One service-area decision for the current call.

    Attributes:
        in_area: True, False, or None when the area is unknown.
        status: Stable status code for logs and tests.
        zip_or_area: The ZIP digits used for the check, or the raw value when unknown.
        message: Operator message for this path. Not spoken to the caller.
    """

    in_area: bool | None
    status: str
    zip_or_area: str
    message: str


class AreaLookup(Protocol):
    """Loads the service ZIPs for one tenant."""

    def service_zips(self, tenant_id: str) -> frozenset[str]:
        """Return this tenant's service ZIPs.

        Args:
            tenant_id: The company id from the verified call session.

        Returns:
            The ZIPs this company serves.
        """
        ...


class SettingsAreaLookup:
    """Reads service ZIPs from the company settings already bound to the session."""

    def __init__(self, settings: CompanySettings) -> None:
        self._settings = settings

    def service_zips(self, tenant_id: str) -> frozenset[str]:
        """Return the settings ZIPs for this session tenant.

        Args:
            tenant_id: The company id from the verified call session.

        Returns:
            The configured service ZIPs.

        Raises:
            ValueError: When tenant_id is empty.
        """
        if not str(tenant_id or "").strip():
            raise ValueError("tenant_id must come from the verified call")
        return self._settings.service_zips


class FailingAreaLookup:
    """Lookup that always fails. Tests use this to keep the area unknown."""

    def service_zips(self, tenant_id: str) -> frozenset[str]:
        """Raise instead of returning ZIPs.

        Args:
            tenant_id: The company id from the verified call session.

        Returns:
            Never returns.

        Raises:
            RuntimeError: Always, so the check stays unknown.
        """
        raise RuntimeError("service-area lookup failed")


class ServiceAreaCheck:
    """Decides in-area from the session tenant's own ZIP list."""

    def __init__(self, lookup: AreaLookup) -> None:
        self._lookup = lookup

    def decide(self, tenant_id: str, zip_or_area: str) -> AreaResult:
        """Check one ZIP against this tenant's service area.

        Args:
            tenant_id: The company id from the session. Never taken from the caller or the model.
            zip_or_area: The ZIP collected from the caller.

        Returns:
            In-area, out-of-area, or unknown. A missing ZIP, empty ZIP list, or lookup
            failure stays unknown.
        """
        tenant = str(tenant_id or "").strip()
        digits = _zip_digits(zip_or_area)
        if not tenant:
            return _unknown("missing_tenant", digits or str(zip_or_area or ""))
        if not digits:
            return _unknown("unknown_zip", str(zip_or_area or ""))
        loaded = _load_zips(self._lookup, tenant)
        if loaded is None:
            return _unknown("lookup_failed", digits)
        if not loaded:
            return _unknown("no_zips", digits)
        if digits in loaded:
            return AreaResult(True, "in_area", digits, OPERATOR_MESSAGES["in_area"])
        return AreaResult(False, "out_of_area", digits, OPERATOR_MESSAGES["out_of_area"])


def _zip_digits(zip_or_area: str) -> str:
    """Return a usable five-digit ZIP, or an empty string.

    Args:
        zip_or_area: Raw ZIP or area text from the caller.

    Returns:
        Five digits when the ZIP is usable. Empty when missing, short, or 00000.
    """
    digits = "".join(ch for ch in str(zip_or_area or "") if ch.isdigit())
    if len(digits) != 5 or digits == "00000":
        return ""
    return digits


def _load_zips(lookup: AreaLookup, tenant_id: str) -> frozenset[str] | None:
    """Load tenant ZIPs, or None when the lookup fails.

    Args:
        lookup: The tenant ZIP source.
        tenant_id: The company id from the session.

    Returns:
        The ZIP set, or None when the lookup raises.
    """
    try:
        return frozenset(lookup.service_zips(tenant_id))
    except Exception:
        return None


def _unknown(status: str, zip_or_area: str) -> AreaResult:
    """Build an unknown area result.

    Args:
        status: The unknown-path status code.
        zip_or_area: The ZIP or raw value recorded for this check.

    Returns:
        An AreaResult whose in_area is None.
    """
    return AreaResult(None, status, zip_or_area, OPERATOR_MESSAGES[status])
