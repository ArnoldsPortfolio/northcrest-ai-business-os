"""Tenant workflow engine. F2–F23 register as catalog entries without changing the executor."""

from northcrest_workflows.registry import production_registry

__all__ = ["production_registry"]
