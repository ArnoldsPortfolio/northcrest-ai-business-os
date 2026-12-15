"""Cast a registry object to the port this step is allowed to call."""

from typing import Protocol, cast


class FindsLead(Protocol):
    def find(self, external: str) -> str | None: ...

    def create(self, external: str, name: str) -> str: ...


class OffersSlots(Protocol):
    def offer(self, limit: int) -> list[dict]: ...

    def hold(self, command: dict) -> dict: ...


class TakesPayment(Protocol):
    def link(self, command: dict) -> dict: ...


class MatchesTech(Protocol):
    def match(self, skill: str, area: str) -> str: ...


class OpensTask(Protocol):
    def task(self, summary: dict) -> str: ...


def crm(tool: object) -> FindsLead:
    return cast(FindsLead, tool)


def calendar(tool: object) -> OffersSlots:
    return cast(OffersSlots, tool)


def payments(tool: object) -> TakesPayment:
    return cast(TakesPayment, tool)


def field(tool: object) -> MatchesTech:
    return cast(MatchesTech, tool)


def notify(tool: object) -> OpensTask:
    return cast(OpensTask, tool)
