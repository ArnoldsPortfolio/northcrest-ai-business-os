# Ship a feature

Analogy: building one room at a time, with the lights wired before the walls go up. One room, finished, inspected, then the next.

## Steps
1. **One feature per request** (a PR holds one or two; see pr-size.md). If the request holds more, do one and say so.
2. **Write the acceptance criteria first**, in plain words, and show them. "A lead typed in by staff, with the text box ticked, gets one text that states the visit."
3. **Find what already exists.** Search before you build. Several "missing" features were half there (for example a calendar that already had drag and drop).
4. **Build the smallest vertical slice**: database, service, route, screen, test. Not all the database first.
5. **Test it for real**, not just with unit tests. Run the app and use the screen. Say what you could not test (a real phone, a real SignalWire number).
6. **Keep the docs current in the same change**: `docs/architecture/ARCHITECTURE.md` (a section for the feature), `AGENTS.md` (migration head, status), `README.md` if a feature changed, an ADR if you overturned one.
7. **Run the checks** (see below), commit, push, open the PR.
8. **Wait for all 6 checks to pass.** Tell Arnold what changed and what was not verified.
9. **Merge only when Arnold says so in this conversation.** Approval covers the PRs he named. New or extra work needs new approval.

## Checks before the PR
- Python: `ruff check .`, `ruff format --check .`, `pytest` on a fresh database (see local-test-environment.md).
- Desk: see frontend-testing.md.
- Known: `ruff check` reports one E501 in `alembic/versions/0033_lead_intake_texting.py`. It is not yours.

## Commands
```bash
git fetch -q origin main && git checkout -q -B claude/<topic> FETCH_HEAD
git -c push.negotiate=true push origin claude/<topic>
gh api repos/ArnoldsPortfolio/northcrest-ai-business-os/pulls -f head=claude/<topic> -f base=main -f title="..." -F body=@body.md --jq .number
gh api repos/ArnoldsPortfolio/northcrest-ai-business-os/commits/<sha>/check-runs --jq '[.check_runs[]|.conclusion//"x"]|join(",")'
gh api -X PUT repos/ArnoldsPortfolio/northcrest-ai-business-os/pulls/<n>/merge -f merge_method=merge --jq .merged
```
Wait until the check line shows six `success` values and no `x`. Merge uses a merge commit.

## Commit and PR text
- Every commit ends with the `Co-Authored-By` and `Claude-Session` lines your session gives you.
- The PR body has: What, Tests (real numbers), Not done. It ends with the generated-with line and the session link.
- Never put a model name in a commit, a code comment, or a PR body.

## Never
- Merge or deploy on your own. Railway deploys `main` to staging after a merge; that is the only deploy.
- Ask for a secret in chat. Keys go in Railway variables.
- Use real people or companies in seed data or examples.
