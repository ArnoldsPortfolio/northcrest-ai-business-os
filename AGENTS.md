# Agent instructions for this repository

This repository is in design review. Arnold Morales has not approved the build.

- Read [docs/architecture/ARCHITECTURE.md](docs/architecture/ARCHITECTURE.md) and [docs/agents/README.md](docs/agents/README.md) before changing the product.
- Do not add application code, infrastructure, or a deployment until Arnold approves the design.
- Seed data and examples use fictional people and companies.
- Legal and compliance sentences for consent, recording, quiet hours, fees, and data deletion stay as marked placeholders for Arnold or his counsel.
- When application code does land, keep the architecture current in the same change: update `docs/architecture/ARCHITECTURE.md`, the C4 diagrams inside it, any ADR the change overturns, and `MERMAID.md`. Generate `MERMAID.md` from the code with [MERMAID_ARCHITECTURE_PROMPT.md](MERMAID_ARCHITECTURE_PROMPT.md). Do not invent execution paths.
- Agents in the product (Intake, Qualification, and the rest) follow `docs/agents/`. Those files govern runtime behavior. This file governs work in the repository.
