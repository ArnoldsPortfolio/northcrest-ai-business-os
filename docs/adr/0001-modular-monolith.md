# ADR 0001: Modular monolith, with a thin voice edge

Date: 2026-12-12
Status: Proposed — waiting for Arnold's design review

## Context

North Crest AI Business OS has to be usable in about two weeks, run for about $100–$300 a month, and serve 100 or more tenants. One person maintains it, with coding agents. The domain is one customer journey plus a back office, not a set of products that need to deploy on different schedules.

## Decision

Ship one modular monolith.

- The Python API and the LangGraph brain run in one process. Feature packages talk through ports. The API process is the composition root: it is the only request path that wires ports to adapters.
- A separate Python worker process runs the outbox and the scheduler. It shares the same code and the same database. It is a second entry point, not a second domain model.
- The voice gateway is a small TypeScript process because it is a different runtime and it must not touch the database. It speaks to the caller and delegates decisions to the brain over HTTP. It holds no business rules that the brain also owns.
- The staff UI is a Next.js app. It talks to the API. It holds no business rules.
- Split a domain service out only when a measured bottleneck says so. The voice gateway is already separate because of runtime and the database rule, not because the domain is split.

## Options considered

- One unstructured application. Faster for a weekend, and expensive the moment a second feature reaches into the first feature's tables.
- Microservices per flow or per agent. Independent deploys, network failures between every handoff, and a local setup that fights the two-week timeline and the hosting budget.
- A modular monolith matches the team, the budget, and the fact that every flow shares one tenant, one contact, and one conversation.

## Consequences

- Package boundaries have to be enforced in review and, once code exists, by a boundary test. Agents import ports. They do not import adapters.
- The API and the worker deploy as two Railway services from one codebase.
- Domain changes ship together. That is acceptable at this size.
- A later split, if voice concurrency or the worker ever demands it, starts from a port that already exists.
