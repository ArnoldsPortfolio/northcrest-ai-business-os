"""Optional Railway deploy status. Missing token is not_configured. A failed fetch is unavailable."""

import os

import httpx

_ENDPOINT = "https://backboard.railway.com/graphql/v2"
_QUERY = """
query deployments($input: DeploymentListInput!, $first: Int) {
  deployments(input: $input, first: $first) {
    edges { node { id status createdAt } }
  }
}
"""


class RailwayDeploy:
    def snapshot(self, client: httpx.Client | None = None) -> dict:
        token = os.environ.get("RAILWAY_API_TOKEN", "").strip()
        if not token:
            return {"status": "not_configured"}
        ids = _ids()
        if ids is None:
            return {"status": "unavailable"}
        try:
            return self._fetch(token, ids, client)
        except Exception:
            return {"status": "unavailable"}

    def _fetch(self, token: str, ids: dict, client: httpx.Client | None) -> dict:
        payload = {"query": _QUERY, "variables": {"input": ids, "first": 1}}
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        own = client is None
        http = client or httpx.Client(timeout=4.0)
        try:
            response = http.post(_ENDPOINT, json=payload, headers=headers)
            response.raise_for_status()
            return _present(response.json())
        finally:
            if own:
                http.close()


def _ids() -> dict | None:
    project = os.environ.get("RAILWAY_PROJECT_ID", "").strip()
    service = os.environ.get("RAILWAY_SERVICE_ID", "").strip()
    environment = os.environ.get("RAILWAY_ENVIRONMENT_ID", "").strip()
    if not (project and service and environment):
        return None
    return {"projectId": project, "serviceId": service, "environmentId": environment}


def _present(body: dict) -> dict:
    edges = (((body or {}).get("data") or {}).get("deployments") or {}).get("edges") or []
    if not edges:
        return {"status": "unavailable"}
    node = edges[0].get("node") or {}
    return {
        "status": str(node.get("status") or "unavailable"),
        "deployment_id": str(node.get("id") or ""),
        "created_at": str(node.get("createdAt") or ""),
    }
