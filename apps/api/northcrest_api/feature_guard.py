"""Refuse a signed-in company when its plan turns a feature off."""

from fastapi import HTTPException, Request
from northcrest_core.entitlements import FEATURE_OFF, feature_for_path
from northcrest_db.entitlement_store import TenantEntitlementStore
from northcrest_db.session import tenant_connection


def require_feature(feature: str):
    """FastAPI dependency: 403 when the session tenant cannot use this feature."""

    def _check(request: Request) -> None:
        FeatureGuard().enforce(request, feature)

    return _check


class FeatureGuard:
    def refusal(self, request: Request) -> str | None:
        feature = feature_for_path(request.url.path)
        if feature is None:
            return None
        return None if self._allowed(request, feature) else FEATURE_OFF

    def enforce(self, request: Request, feature: str) -> None:
        if not self._allowed(request, feature):
            raise HTTPException(status_code=403, detail=FEATURE_OFF)

    def _allowed(self, request: Request, feature: str) -> bool:
        user = _optional_user(request)
        if user is None:
            return True
        from northcrest_api.main import settings

        with tenant_connection(settings().database_url, user.tenant_id) as conn:
            return TenantEntitlementStore(conn).current().allows(feature)


def _optional_user(request: Request):
    from fastapi import HTTPException as FastAPIHTTPException

    from northcrest_api.main import current_user

    if not request.cookies.get("nc_session"):
        return None
    try:
        return current_user(request)
    except FastAPIHTTPException:
        return None
