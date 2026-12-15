"""Failures the import routes map to HTTP."""


class ImportError_(Exception):
    """Base. Named with a suffix so it is not the builtin."""


class ImportForbidden(ImportError_):
    """The session role may not import."""


class ImportRejected(ImportError_):
    """The file or the mapping cannot be used."""
