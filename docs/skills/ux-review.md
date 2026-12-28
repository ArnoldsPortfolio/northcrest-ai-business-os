# UX review

Analogy: a restaurant walk-through before opening. Sit in a seat, order something, and see what the customer sees.

Use with `docs/UX_STANDARDS.md` (the rules). This card is how to check them.

## Steps
1. Start the demo app (no backend needed):
   ```bash
   cd apps/admin-web && NEXT_PUBLIC_DESK_ADAPTER=mock npx next dev --port 3100
   ```
2. Open the screen at **1440 px wide** and at **390 px wide** (iPhone size). Take a screenshot of each and look at them.
3. Check each point:
   - One obvious next step. About five choices up front.
   - Plain words. No jargon, no codes, no "meeting" where we say "event".
   - Loading, empty and error states each say what happened and what to do.
   - No sideways page scroll at 390 px: `document.documentElement.scrollWidth === innerWidth`.
   - Tap targets at least 40 px high (`min-h-10`).
   - Nothing important hidden behind the floating chat and Listen buttons.
   - Keyboard: every control reachable, visible focus.
4. Add a check to `scripts/demo_e2e.js` for the new behavior, then run it (`node scripts/demo_e2e.js`). Every check must PASS.
5. Anything draggable also works by touch and shows where it will land. A move can be undone. A created thing is visible the moment it is saved.

## Gotchas we hit
- A `sr-only` span inside a label can make the page scroll sideways; give the label `relative`.
- A saved item can vanish if the current filter hides it. Switch to a tab that shows it and say so.
- `/calendar` is a 404. The calendar is at `/dispatch`.

## Stop the dev server when done
Stop only the process you started.
