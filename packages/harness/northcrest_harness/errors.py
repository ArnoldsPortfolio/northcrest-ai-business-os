"""Failures the harness reports. A step does not raise a vendor error past this module."""


class HarnessError(Exception):
    """Base for a refused or exhausted harness run."""


class HarnessRefused(HarnessError):
    """The step is not allowed to run."""


class HarnessBlocked(HarnessError):
    """Screening or the verifier stopped the run before a side effect."""


class Retryable(HarnessError):
    """The port failed in a way F23 will retry."""


class Exhausted(HarnessError):
    """F23 spent the three tries."""
