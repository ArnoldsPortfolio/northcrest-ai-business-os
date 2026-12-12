"""Append-only reducers for LangGraph state."""


def append_list(left: list | None, right: list | None) -> list:
    return list(left or []) + list(right or [])


def merge_dict(left: dict | None, right: dict | None) -> dict:
    return {**(left or {}), **(right or {})}
