"""Chains the domain workflows end to end. Each keeps its own engine, store and fake world; a chain shares one clock and passes real outputs along.

This is test support only: it adds no feature to the engine.
"""

from northcrest_workflows.engine.scenario import Scenario

START = "2026-12-30T12:00:00Z"


class Chain:
    def __init__(self, start: str = START) -> None:
        self.begin, self.stages = start, {}

    def add(self, name: str, library: str, ports: dict | None = None) -> Scenario:
        stage = Scenario({"library": library, "ports": ports or {}, "events": [], "start_time": self.begin})
        self.stages[name] = stage
        return stage

    def do(self, name: str, *events: dict) -> Scenario:
        stage = self.stages[name]
        for event in events:
            stage._do(event)
        return stage

    def start(self, name: str, trigger: str, payload: dict, dry_run: bool = False) -> Scenario:
        return self.do(name, {"do": "start", "trigger": trigger, "payload": payload, **({"dry_run": True} if dry_run else {})})

    def advance(self, seconds: float) -> None:
        for stage in self.stages.values():
            stage._do({"do": "advance_time", "seconds": seconds})

    def world(self, name: str) -> dict:
        return self.stages[name].world.observe()

    def texts(self) -> list[dict]:
        return [t for stage in self.stages.values() for t in stage.world.texts]

    def complete(self, name: str, step: str, trigger: str) -> None:
        """A person finishes a task on the run started with this trigger key."""
        stage = self.stages[name]
        run = next(r for r in stage.store.runs.values() if trigger in r["idempotency_key"])
        stage.engine.complete_task(run["id"], step, "u1")
