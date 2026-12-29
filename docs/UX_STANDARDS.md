# UX standards (directive)

This file governs how screens are designed and changed. Read it before any change a user can see. It sits next to `AGENTS.md`: that file governs how we work, this one governs how the product feels.
Analogy: a good restaurant host seats you without a lecture, answers before you ask, and never leaves you lost. Every screen should do the same.

**Words.** MUST means a change is not ready without it. SHOULD means do it unless you write down why not. MUST NOT is a hard stop.

## The one rule

**Make the next step obvious.** If a first-time owner cannot say what to do next within five seconds of seeing a screen, the screen is not done.

## The twelve principles (the base)

1. **Clarity over cleverness.** Plain words and obvious controls. A screen MUST NOT show internal terms to owners: no "cascade", "Gather", "webhook", "OAuth", "ads_read", "A2P 10DLC", "Railway". Say what it does for the plumber ("Missed calls are answered and saved as leads"). Admin-only setup pages may name the tool, never owner pages.
2. **Hierarchy.** One primary action per screen, visually the largest. Everything else is smaller or quieter. Use size, weight and space, not more colors.
3. **Consistency.** Same thing, same look, same place, same words. Reuse the components in `apps/admin-web/components/` before making a new one. A new pattern needs a reason in the PR.
4. **Less, not more.** Show about five choices up front (tabs, menu items, buttons in a row). Put the rest under "More". MUST NOT add a sixth top-level tab to a page without removing or folding one.
5. **Feedback.** Every action gets a visible response: working, done, or a plain error. MUST NOT leave a button that seems to do nothing.
6. **Forgiveness.** Prefer undo over "Are you sure?". Confirm only what is costly or cannot be taken back (sending an invoice, making a payment, deleting data). MUST NOT confirm something the user just asked for.
7. **Real empty and error states.** Every list, chart and panel has a loading state, an empty state that says what to do, and an error state that says what happened and offers a retry. MUST NOT ship "could not be loaded" with no next step.
8. **Accessible by default.** Text contrast at least 4.5 to 1. Every control reachable and usable with the keyboard. Every icon-only button has a label. Every page has one `h1`. Form fields have labels. Status messages are announced (`role="status"`).
9. **Phone first.** Design the narrow screen first. MUST NOT scroll sideways at 390 px wide. Touch targets at least 40 px high (`min-h-10`), and the main action sits where a thumb reaches (Fitts's Law, see 17). Wide tables scroll inside their own box, never the page.
10. **Fast feels good.** Aim to respond to every tap in under 400 ms, even if only with a pressed state or a skeleton (the Doherty Threshold). Never a blank page. Anything over about one second shows progress.
11. **Respect the user's time.** Get a new owner to a first success in under two minutes. One next step at a time, not a wall of setup. Build the few things owners do most first and make them excellent (the Pareto Principle: about 20% of features carry 80% of the use).
12. **Test with real people.** Opinions, ours included, are guesses until someone uses it. Prefer watching three real owners over debating for a day.

## Seven more principles, from the Laws of UX

These come from [lawsofux.com](https://lawsofux.com/), a collection of 30 laws of human behavior. The twelve above already cover some of them. These seven cover the rest. Same words as above: MUST, SHOULD, MUST NOT.

13. **Group related things.** (Law of Proximity, Common Region, Similarity, Uniform Connectedness, Prägnanz.) Put things that belong together close, and leave more space between groups than inside them. Use a box or card only to say "these go together", never for decoration. Things that look alike MUST act alike, and a thing that looks different MUST be different. Link related items with a line, a shared edge or the same color. Choose the simplest shape that reads clearly.
14. **Lighten the load.** (Cognitive Load, Miller's Law, Working Memory, Chunking, Hick's Law, Choice Overload, Occam's Razor.) A list or menu over about seven items SHOULD be grouped, filtered or searchable (the Sales list has stage filters with counts). Break long numbers and long forms into chunks. MUST NOT make people remember something from one screen to use on the next: show it where they decide. Fewer steps beat clever steps. Preselect the sensible default, and when two options do the same job, remove one.
15. **Speak the owner's model.** (Mental Model, Jakob's Law, Paradox of the Active User, Tesler's Law.) Use the owner's words and shapes they already know: calendar, inbox, invoice, visit, lead. People will not read a manual, so teach in the place it is needed (a one-line hint beside the control, an empty state that says what to do). Complexity does not disappear, so the system absorbs it (detects, defaults, fills in) and the owner is not handed it. Follow familiar patterns from tools they already use unless you have a reason and a test.
16. **Be generous in, strict out.** (Postel's Law.) Accept a phone number, date, email or name however a person types it: spaces, dashes, brackets, capitals. Then store and show one clean form. A rejection MUST say what is wrong and how to fix it in one sentence.
17. **Reachable, and one thing stands out.** (Fitts's Law, Von Restorff Effect, Serial Position Effect, Selective Attention.) The main action is big and close to where the thumb or cursor already is. Exactly one thing on a screen stands out (the primary button, the next step); if everything is highlighted, nothing is. Put the most important items first or last in a list, tab strip or menu, and the least important in the middle. People look only at what serves their goal, so critical information MUST NOT live in a banner, a footer or the far corner, and alerts stay rare.
18. **Show progress, finish well.** (Goal-Gradient Effect, Zeigarnik Effect, Peak-End Rule, Flow, Parkinson's Law.) Multi-step work shows how far along it is ("3 of 5") and the next step. Unfinished work is saved and offered again ("Pick up where you left off"). The moment of first success and the end of every task say what happened and what comes next, because people judge the whole by its peak and its end. Do not break focus with pop-ups while someone is mid-task. Keep forms short, since a task grows to fill the time it is given.
19. **Honest defaults, and it should look good.** (Cognitive Bias, Aesthetic-Usability Effect.) People accept defaults, so defaults MUST be what the person would choose on their own. MUST NOT pre-tick consent boxes, hide the cheaper option, or push people with fake urgency. A polished, calm look makes the product feel easier and more trustworthy, so keep spacing, alignment and type tidy, but never trade clarity for decoration.

### Every law on the site, and where it lives here

| Law of UX | Where |
|-----------|-------|
| Aesthetic-Usability Effect | 19 |
| Choice Overload | 4, 14 |
| Chunking | 14 |
| Cognitive Bias | 19 |
| Cognitive Load | 14 (and 1, 4, 11) |
| Doherty Threshold | 10 |
| Fitts's Law | 9, 17 |
| Flow | 18 |
| Goal-Gradient Effect | 18 |
| Hick's Law | 4, 14 |
| Jakob's Law | 3, 15 |
| Law of Common Region | 13 |
| Law of Proximity | 13 |
| Law of Prägnanz | 13 |
| Law of Similarity | 13 |
| Law of Uniform Connectedness | 13 |
| Mental Model | 1, 15 |
| Miller's Law | 14 |
| Occam's Razor | 14 |
| Paradox of the Active User | 15 |
| Pareto Principle | 11 |
| Parkinson's Law | 18 |
| Peak-End Rule | 18 |
| Postel's Law | 16 |
| Selective Attention | 17 |
| Serial Position Effect | 17 |
| Tesler's Law | 15 |
| Von Restorff Effect | 17 |
| Working Memory | 14 |
| Zeigarnik Effect | 18 |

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

- [ ] I can state the one primary action on each changed screen, and it is the one thing that stands out (13, 17).
- [ ] No internal term appears on an owner screen (search the diff for the words in principle 1).
- [ ] Loading, empty and error states exist and read well.
- [ ] No more than about five top-level choices per strip or menu.
- [ ] Related things are grouped; lists over about seven items are grouped, filtered or searchable (13, 14).
- [ ] Inputs accept messy typing and say how to fix a mistake in one sentence (16).
- [ ] Multi-step work shows progress, saves unfinished work, and ends by saying what happened and what is next (18).
- [ ] Defaults are honest: no pre-ticked consent, no fake urgency (19).
- [ ] Every tap answers in under about 400 ms, even if only with a pressed state or skeleton (10).
- [ ] Keyboard only: I reached and used every control. Icon buttons have labels.
- [ ] Looked at 390 px (phone) and about 810 px (tablet): no sideways page scroll, touch targets 40 px or more.
- [ ] Contrast checked on any new color pair.
- [ ] A screenshot at desktop and phone width is in the PR.
- [ ] `npx biome check`, `npx tsc --noEmit` and `npx vitest run` are clean in `apps/admin-web`.

## Automated checks we keep running

- Biome accessibility rules run in `npm run lint` (warnings must not go up; the count is 42, with 0 errors; update this number when you lower it).
- `scripts/demo_e2e.js` drives the demo-mode app on a desktop and a phone and checks the get-started card, the Finance tab count, the More menu, and no sideways scroll. Extend it when you add a screen. Start the demo with `cd apps/admin-web && NEXT_PUBLIC_DESK_ADAPTER=mock npx next dev --port 3100`, then `node scripts/demo_e2e.js`.
- `scripts/ux_audit.js` visits 16 screens at desktop and phone width and fails on sideways scroll at 390 px, a page without exactly one `h1`, unlabeled form fields, and buttons or links with no name. Run it after the demo is up, the same way as `demo_e2e.js`.
- `tests/test_voice_callers.py` runs five kinds of callers through the phone script and checks the lines are short and plain.

## Keeping this file alive

- **Owner:** Arnold decides what changes here. Claude and other contributors propose changes in a pull request.
- **Review every quarter, and after every pilot company's feedback round.** Remove rules nobody follows, add the ones real users showed us.
- **Learn from users.** When a pilot owner gets stuck, write the cause here as a rule or a check, in the same change as the fix.
- **Measure.** Track these during the pilot and write the numbers in `docs/runbooks/pilot-readiness.md`: time from sign-up to the first lead, get-started steps finished per company, and support questions per week by screen.
- **Not done until verified.** Screens judged on desktop only are not done. Real iPhone and Safari checks are still owed (emulation only so far).

## Where the rules come from

The twelve base principles are our own. Principles 13 to 19 and the table map the 30 laws on [lawsofux.com](https://lawsofux.com/) (Jon Yablonski) to rules for this product. Definitions here are paraphrased. When the site adds a law, add a row to the table and fold it into a principle.

## Related

`AGENTS.md` (rules of work), `docs/ux-roadmap.md` (planned UX work), `docs/runbooks/pilot-readiness.md` (pilot checklist), `docs/agents/` (how agents speak).
