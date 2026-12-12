"""The only package that knows how a tenant id is chosen."""

from northcrest_tenancy.binding import TrustedTenant, bind_staff, reject_body_tenant

__all__ = ["TrustedTenant", "bind_staff", "reject_body_tenant"]
