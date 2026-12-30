# PR size

Analogy: a building inspector who signs off one job at a time. A permit that covers the kitchen, the roof and the wiring gets sent back to be split.

## The rule
A pull request holds **one or two features**, each with its own acceptance criteria. Tests, docs and the migration for those features ride along in the same PR.

## Before you open the PR
1. Write the one-line summary. If it needs "and" between two unrelated things, it is two PRs.
2. List the feature areas you touched: backend packages (`packages/*`, `apps/api`), desk feature folders (`apps/admin-web/features/*`), desk routes. More than about six means it has probably grown.
3. If a second feature turned up mid-build, finish and push the first, then branch again from `main` for the second.
4. Cleanups you notice on the way go in their own PR, unless they are a line or two in a file you already changed.

## The check
CI runs `python scripts/pr_size_check.py origin/main` on every pull request. It warns above 6 feature areas or 40 source files (tests, docs, migrations and lock files are not counted). It is a warning, never a failure: some changes are legitimately wide, such as a rename. If you keep it wide on purpose, say why in the PR body.

Run it yourself: `git fetch -q origin main && python scripts/pr_size_check.py origin/main`.

## Done well
- Human approvals: policy, gate, role checks, rules, screen, migration. One feature.
- Sales Agent as a Personal Assistant instance: one feature, one backend package.
