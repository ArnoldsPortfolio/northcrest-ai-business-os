"""One process per agent. The API calls this over HTTP when the runtime adapter says so."""

import os

from fastapi import FastAPI

app = FastAPI(title="North Crest agent runtime")
AGENT_KEY = os.environ.get("AGENT_KEY", "unassigned")


@app.get("/health")
def health() -> dict:
    return {"ok": True, "agent_key": AGENT_KEY, "mode": "container"}


@app.post("/run")
def run(body: dict | None = None) -> dict:
    payload = body or {}
    return {
        "agent_key": AGENT_KEY,
        "mode": "container",
        "isolated": True,
        "accepted": payload.get("flow_id"),
    }


def main() -> None:
    import uvicorn

    port = int(os.environ.get("PORT", "8080"))
    uvicorn.run(app, host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
