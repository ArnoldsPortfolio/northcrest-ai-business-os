# ADR 0012: Each agent process is behind AgentRuntime

Date: 2026-12-12
Status: Accepted for the build

## Context

Arnold asked for each agent to have its own computer, on budget VMs for now, with a path to AWS that is an adapter swap.

## Decision

- `RuntimePort.execute(agent_key)` is the only way the desk asks an agent process to run.
- `MockAgentRuntime` runs in-process for tests.
- `HttpAgentRuntime` POSTs to `http://agent-<key>:8080/run`.
- `docker-compose.yml` starts one container per agent from the same image, with `AGENT_KEY` set. The voice gateway is its own Node image and has no database URL.
- An AWS adapter would launch the same command on ECS, EC2, or Firecracker and register the same URLs. Agents do not change.

## Consequences

- Local `docker compose up` is heavier than `scripts/dev.sh`, which keeps the graph in the API process.
- The containers are prepared and not deployed to a host.
