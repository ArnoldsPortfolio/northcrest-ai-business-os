"""Setup failures. Messages are safe to show to a company owner."""


class OnboardingError(Exception):
    """Base for setup failures the API maps to HTTP."""


class OnboardingRejected(OnboardingError):
    """The answer cannot be saved."""


class OnboardingForbidden(OnboardingError):
    """This role cannot change setup."""
