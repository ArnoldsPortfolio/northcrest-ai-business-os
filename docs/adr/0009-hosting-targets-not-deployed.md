# ADR 0009: Vercel, Railway, and Neon are the targets; do not deploy yet

Date: 2026-12-12
Status: Proposed — waiting for Arnold's design review

## Context

Arnold confirmed the hosts and the budget: Vercel for the frontend, Railway for the backend, Neon Postgres, about $100–$300 a month. He also said not to deploy as part of this work. The design has to fit those hosts so the later deploy is configuration, not a rewrite.

## Decision

- Admin web: Vercel. The Next.js app binds its server features to the platform's defaults and talks to the API over HTTPS.
- API (brain in-process) and worker: Railway, two services from one repo. Each listens on `0.0.0.0` and the platform `PORT`.
- Voice gateway: Railway, its own service, because it is TypeScript and it must not take a database URL.
- Database: Neon, with the pooled connection string for the API and the worker, and a direct connection for migrations.
- Secrets live in the host's secret store. The repo gets `.env.example` only, when the build starts. This design PR commits no environment files with real values.
- Nothing in this design review is deployed, provisioned, or pointed at a live Neon project.

## Options considered

- Deploy a preview now so the design is clickable. That spends budget and freezes a design he has not approved.
- A larger host or a Kubernetes cluster. More room, and more operations than v1 needs.

## Consequences

- The filesystem on the hosts is ephemeral. Recordings, exports, and proposals go to object storage through `StoragePort` when that adapter is real. The v1 mock stores bytes in Postgres only for local development, and the port already treats them as blobs so they can move.
- Health checks are plain HTTP on the API and the voice gateway.
- A later deploy PR is the one that adds host config files and wires secrets. It still waits for an explicit yes.
