# UX standards (directive)

This file governs how screens are designed and changed. Read it before any change a user can see. It sits next to `AGENTS.md`: that file governs how we work, this one governs how the product feels.
Analogy: a good restaurant host seats you without a lecture, answers before you ask, and never leaves you lost. Every screen should do the same.

**Words.** MUST means a change is not ready without it. SHOULD means do it unless you write down why not. MUST NOT is a hard stop.

## The one rule

**Make the next step obvious.** If a first-time owner cannot say what to do next within five seconds of seeing a screen, the screen is not done.

## The twelve principles

1. **Clarity over cleverness.** Plain words and obvious controls. A screen MUST NOT show internal terms to owners: no "cascade", "Gather", "webhook", "OAuth", "ads_read", "A2P 10DLC", "Railway". Say what it does for the plumber ("Missed calls are answered and saved as leads"). Admin-only setup pages may name the tool, never owner pages.
2. **Hierarchy.** One primary action per screen, visually the largest. Everything else is smaller or quieter. Use size, weight and space, not more colors.
3. **Consistency.** Same thing, same look, same place, same words. Reuse the components in `apps/admin-web/components/` before making a new one. A new pattern needs a reason in the PR.
4. **Less, not more.** Show about five choices up front (tabs, menu items, buttons in a row). Put the rest under "More". MUST NOT add a sixth top-level tab to a page without removing or folding one.
5. **Feedback.** Every action gets a visible response: working, done, or a plain error. MUST NOT leave a button that seems to do nothing.
6. **Forgiveness.** Prefer undo over "Are you sure?". Confirm only what is costly or cannot be taken back (sending an invoice, making a payment, deleting data). MUST NOT confirm something the user just asked for.
7. **Real empty and error states.** Every list, chart and panel has a loading state, an empty state that says what to do, and an error state that says what happened and offers a retry. MUST NOT ship "could not be loaded" with no next step.
8. **Accessible by default.** Text contrast at least 4.5 to 1. Every control reachable and usable with the keyboard. Every icon-only button has a label. Every page has one `h1`. Form fields have labels. Status messages are announced (`role="status"`).
9. **Phone first.** Design the narrow screen first. MUST NOT scroll sideways at 390 px wide. Touch targets at least 40 px high (`min-h-10`). Wide tables scroll inside their own box, never the page.
10. **Fast feels good.** Show a skeleton while loading, never a blank page. Anything over about one second shows progress.
11. **Respect the user's time.** Get a new owner to a first success in under two minutes. One next step at a time, not a wall of setup.
12. **Test with real people.** Opinions, ours included, are guesses until someone uses it. Prefer watching three real owners over debating for a day.

## Moving and creating things

- Anything a person can drag MUST also work by touch (press, move, let go) and MUST show where it will land.
- A move MUST be undoable for a few seconds ("Moved X to Tue 2:00 PM. Undo").
- Something a person creates MUST be visible the moment it is saved. If the current filter or tab would hide it, switch to one that shows it and say so.
- Long lists show compact rows. Details open on tap. Filters and search sit above the list, with counts.

## Dead ends are bugs

- A placeholder MUST lead somewhere useful (for example "On the way. Ask your assistant for now.") or be removed. "Coming soon" with nothing behind it is a dead end.
- A feature the company's plan does not include MUST NOT appear as a next step (the get-started checklist already hides locked steps).
- Setup that needs a person outside the app says who to ask ("Ask your Northcrest admin to turn it on").

## Words we use

- Write for a busy tradesperson reading on a phone. Short sentences. Active voice. Name the thing ("your customers", not "contact records").
- Buttons say what happens: "Send invoice", "Do this next". Not "Submit", "OK", "Proceed".
- Agent and phone text never uses the word "please" (`tests/test_plain_text.py` enforces it for phone lines).
- Legal and consent wording stays a marked placeholder until counsel supplies it (see `AGENTS.md`).
- Fictional names and numbers only in demo data.

## Before you open a pull request (UX checklist)

Tick every box that applies. Put the result in the PR body.

- [ ] I can state the one primary action on each changed screen.
- [ ] No internal term appears on an owner screen (search the diff for the words in principle 1).
- [ ] Loading, empty and error states exist and read well.
- [ ] No more than about five top-level choices per strip or menu.
- [ ] Keyboard only: I reached and used every control. Icon buttons have labels.
- [ ] Looked at 390 px (phone) and about 810 px (tablet): no sideways page scroll, touch targets 40 px or more.
- [ ] Contrast checked on any new color pair.
- [ ] A screenshot at desktop and phone width is in the PR.
- [ ] `npx biome check`, `npx tsc --noEmit` and `npx vitest run` are clean in `apps/admin-web`.

## Automated checks we keep running

- Biome accessibility rules run in `npm run lint` (warnings must not go up; the count after the pilot-readiness change is 40, with 0 errors; update this number when you lower it).
- `scripts/demo_e2e.js` drives the demo-mode app on a desktop and a phone and checks the get-started card, the Finance tab count, the More menu, and no sideways scroll. Extend it when you add a screen. Start the demo with `cd apps/admin-web && NEXT_PUBLIC_DESK_ADAPTER=mock npx next dev --port 3100`, then `node scripts/demo_e2e.js`.
- `tests/test_voice_callers.py` runs five kinds of callers through the phone script and checks the lines are short and plain.

## Keeping this file alive

- **Owner:** Arnold decides what changes here. Claude and other contributors propose changes in a pull request.
- **Review every quarter, and after every pilot company's feedback round.** Remove rules nobody follows, add the ones real users showed us.
- **Learn from users.** When a pilot owner gets stuck, write the cause here as a rule or a check, in the same change as the fix.
- **Measure.** Track these during the pilot and write the numbers in `docs/runbooks/pilot-readiness.md`: time from sign-up to the first lead, get-started steps finished per company, and support questions per week by screen.
- **Not done until verified.** Screens judged on desktop only are not done. Real iPhone and Safari checks are still owed (emulation only so far).

## Related

`AGENTS.md` (rules of work), `docs/ux-roadmap.md` (planned UX work), `docs/runbooks/pilot-readiness.md` (pilot checklist), `docs/agents/` (how agents speak).
