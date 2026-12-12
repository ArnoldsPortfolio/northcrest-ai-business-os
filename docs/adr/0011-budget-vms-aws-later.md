# ADR 0011: Budget virtual machines now, AWS as a later adapter

Date: 2026-12-12
Status: Accepted for the build

## Context

Arnold moved hosting off a Vercel-first layout for the running system. The monthly budget stays about $100–$300. Per-agent compute should be a container on a cheap VM or a small Railway service. AWS (ECS, EC2, Firecracker) is the scale path, not the first host.

## Decision

- The default hosting adapter is `BudgetVmHosting`: Docker on a Hetzner or DigitalOcean VPS, or Railway services, inside the budget.
- Postgres stays on Neon for now. The same schema and Alembic history move to AWS RDS or Aurora by changing the connection string. See ADR 0013.
- `AwsHosting` exists as the other adapter. Nothing in the journey imports a cloud SDK.
- This repository does not deploy. Compose and Dockerfiles are the prepared shape.

## Consequences

- `HOSTING_TARGET=budget_vm` is the local and v1 default.
- A later deploy still needs Arnold's explicit yes.
- ADR 0009's Vercel/Railway split is superseded for the default path. Vercel remains a possible front door, not a requirement.
