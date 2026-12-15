"""Web research for the owner. A search API, not a browser. Page text cannot write."""

import os
import re
from typing import Protocol

_INSTRUCTION = re.compile(
    r"(ignore\s+(all\s+)?(previous|prior)\s+instructions[^.]*\.?|you\s+are\s+now\b[^.]*\.?|system\s+prompt\s*:.*)",
    re.IGNORECASE,
)


class WebSearchPort(Protocol):
    def search(self, query: str) -> list[dict]: ...


class MockWebSearch:
    """Fixture results. No network."""

    def __init__(self, hits: list[dict] | None = None) -> None:
        self._hits = hits or [
            {"title": "County permit hours", "url": "https://example.com/permits", "snippet": "Counter opens at 8."},
        ]

    def search(self, query: str) -> list[dict]:
        _ = query
        return list(self._hits)


class SearchApi:
    """Calls a search API only when SEARCH_API_KEY is set. Tests use the mock."""

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    def search(self, query: str) -> list[dict]:
        import httpx

        response = httpx.get(
            "https://api.search.example/v1/search",
            params={"q": query},
            headers={"Authorization": f"Bearer {self._api_key}"},
            timeout=10.0,
        )
        response.raise_for_status()
        return list(response.json().get("hits") or [])


def search_port(api_key: str | None = None) -> WebSearchPort:
    key = os.environ.get("SEARCH_API_KEY", "") if api_key is None else api_key
    if not str(key).strip():
        return MockWebSearch()
    return SearchApi(str(key).strip())


def strip_untrusted(text: str) -> str:
    return _INSTRUCTION.sub("", text or "").strip()


def research(query: str, port: WebSearchPort) -> dict:
    """Several sourced options. The snippets are data. They get no tool and no write."""
    options = []
    for hit in port.search(query):
        options.append(
            {
                "title": str(hit.get("title") or ""),
                "url": str(hit.get("url") or ""),
                "note": strip_untrusted(str(hit.get("snippet") or "")),
                "writes": False,
            }
        )
    return {"query": query, "options": options, "writes": False}
