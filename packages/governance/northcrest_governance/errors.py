"""Failures the governance routes can map to HTTP. None of these carry message bodies."""


class GovernanceForbidden(Exception):
    def __init__(self, detail: str) -> None:
        super().__init__(detail)


class GovernanceRejected(Exception):
    def __init__(self, detail: str) -> None:
        super().__init__(detail)
