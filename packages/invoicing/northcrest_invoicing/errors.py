"""Failures the invoice desk reports to the route."""


class InvoicingError(Exception):
    """Base for invoice desk failures."""


class InvoicingForbidden(InvoicingError):
    """The session role may not see or change invoices."""


class InvoicingRejected(InvoicingError):
    """The request is not allowed in the invoice's current state."""


class InvoicingNotFound(InvoicingError):
    """The row is missing on this tenant."""
