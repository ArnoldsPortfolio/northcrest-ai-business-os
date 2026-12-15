"""Failures the sales routes map to HTTP."""


class SalesError(Exception):
    """Base for sales failures the route maps to HTTP."""


class SalesForbidden(SalesError):
    """The session role may not open Sales."""


class SalesRejected(SalesError):
    """The stage or the owner is not valid."""


class SalesNotFound(SalesError):
    """The lead or quote is missing on this tenant."""
