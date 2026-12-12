### Repository Execution Map Prompt (MERMAID.md)

Standard file for every North Crest Ventures repository. Give this prompt to a coding agent (Cursor Agent mode, not Ask mode) to generate or refresh `MERMAID.md` in the repository root.

---

#### PROMPT: Generate a complete repository execution map

I want you to perform a comprehensive architectural inspection of this entire repository and create a file named `MERMAID.md` in the root directory of the repository.

##### PURPOSE
I want a complete visual reference of my application's architecture, execution paths, triggers, request/response lifecycles, dependencies, and file locations. This is the repository's architectural navigation system: I should be able to open a diagram, follow an execution path, find the files, and read the real implementation.

##### 1. REPOSITORY INVENTORY
- Identify every file in the repository.
- Record its full relative path.
- Categorize files by responsibility.
- Explain what each file does.
- Identify entry points and configuration files.

##### 2. APPLICATION TRIGGERS
Identify every discoverable:
- API endpoint and route
- HTTP method (GET, POST, PUT, PATCH, DELETE)
- Webhook
- User interface event
- Button click / button event
- Form submission
- Scheduled task / cron job
- Background job
- Event listener
- Database operation, and database triggers if applicable
- External service callback

##### 3. EXECUTION PATHS
For every trigger, trace the complete execution path through actual imports and function calls. Document:
- Where execution begins (what initiates it)
- Which file receives the trigger
- Which function or method executes
- Which modules are imported
- Which services are called
- Which repositories are accessed
- Which database models are involved
- Which external providers are invoked
- Where execution ends (the response or side effect)

##### 4. REQUEST/RESPONSE LIFECYCLE
Map each request from initiation to completion. Include:
- Request input
- Validation
- Controllers or route handlers
- Actions
- Services
- Repositories
- Database reads/writes
- External API calls
- Response output (what data is returned)
- Error handling (what errors can occur)

##### 5. MERMAID DIAGRAMS
Use Mermaid syntax. Create separate diagrams for:
- Overall system architecture
- Repository module relationships
- Every major application trigger
- Every API request/response path
- Authentication flows
- Database interactions
- External integrations
- Background processes

Every diagram node representing a source-code component must include its actual filename (for example `appointmentService.ts`, `appointmentRepository.ts`, `createAppointment.ts`). Use full relative paths where practical, because Mermaid nodes are not clickable links to source files in every Cursor view; the paths are what I search for in the Explorer.

Do not force the whole application into one giant diagram. If the repository is too large for one readable diagram, split it into multiple diagrams grouped by feature or execution flow.

Example of the expected style (illustrative only, not this repo):

```mermaid
flowchart TD
    A["HTTP POST /appointments"] --> B["createAppointment.ts"]
    B --> C["appointmentService.ts"]
    C --> D["appointmentRepository.ts"]
    D --> E[("PostgreSQL Database")]
    C --> F["sendReminder.ts"]
    F --> G["twilioProvider.ts"]
    G --> H["SMS Sent"]
```

##### 6. FILE REFERENCE INDEX
Create a complete, searchable index of every discovered file. Every file that appears in a diagram must have an entry. For each file include:
- Full relative path
- Responsibility
- Related modules
- Which execution paths use it

##### 7. DEPENDENCY RELATIONSHIPS
Identify:
- Module dependencies
- Import relationships
- Service dependencies
- Data dependencies
- Database dependencies
- External provider dependencies

Distinguish between direct and indirect dependencies.

##### 8. FOUR ARCHITECTURAL PERSPECTIVES
Keep these separate and clearly labeled:
- **Static dependencies:** what imports or depends on what.
- **Runtime execution:** what actually executes when a trigger occurs.
- **Data flow:** where data originates, gets transformed, and ends up.
- **Control flow:** which functions decide what happens next.

##### 9. ACCURACY REQUIREMENTS (VERY IMPORTANT)
- Do not invent execution paths or behavior.
- Inspect actual source code before documenting.
- Follow actual imports and function calls.
- Mark these separately: confirmed, inferred, unresolved, dynamically generated, dead, and apparently unused paths/files.
- Do not modify application source code.
- Do not refactor or restructure the repository.

##### 10. DOCUMENTATION MAINTENANCE
Include a final section explaining how this document should be updated whenever new files, triggers, endpoints, or execution paths are introduced. Standing rule: whenever a feature is added, modified, or removed, update the architecture documentation to reflect the actual implementation (this rule should also live in the repo's AGENTS.md or a Cursor project rule).

If `MERMAID.md` grows too large, it can later be split into:

```
docs/
└── architecture/
    ├── MERMAID.md
    ├── SYSTEM_OVERVIEW.md
    ├── API_FLOWS.md
    ├── DATABASE_FLOWS.md
    ├── AUTHENTICATION_FLOWS.md
    └── INTEGRATION_FLOWS.md
```

Start with the single root `MERMAID.md`.

##### DELIVERABLE
Create the actual `MERMAID.md` in the repository root. Make it comprehensive, navigable, and organized by architectural responsibility. Do not stop after creating a basic file tree; I want an actual architectural execution map. Explain any coverage limitations at the end.
