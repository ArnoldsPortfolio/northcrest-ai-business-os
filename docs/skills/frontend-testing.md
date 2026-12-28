# Frontend testing

Analogy: three inspectors at the door. The spell-checker (Biome), the structural engineer (tsc), and the test driver (vitest). All three must wave you through.

Run from `apps/admin-web`:
```bash
npx biome check --write . 2>&1 | grep -E "^Found|Checked"
npx tsc --noEmit
npx vitest run 2>&1 | grep -E "Tests |FAIL"
npm run lint
```
- Do not `tail -1` or grep "error" on Biome: it prints huge diagnostics. Read the `Found N warnings` line.
- **Warnings must not go up.** The baseline is 42 warnings and 0 errors. If you lower it, update the number here and in `docs/UX_STANDARDS.md`.
- Biome rewrites files (`--write`). Read what it changed before committing.

## Writing a component test
- First line: `// @vitest-environment happy-dom`
- No testing-library. Use `createRoot` and `act`:
  ```tsx
  const host = document.createElement("div");
  document.body.appendChild(host);
  await act(async () => createRoot(host).render(<Thing />));
  ```
- Mock the network: `vi.mock("@/lib/api", () => ({ api: (...a: unknown[]) => api(...a) }))`.
- Fill an input with the native setter, then dispatch `input`:
  `Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")?.set?.call(input, "text")`.
- Assert what a person sees (text, disabled buttons, the alert), and the request that was sent.
- Show server errors with `serverDetail(error)` from `features/mail/mail.ts`. The API returns JSON `{"detail": "..."}` and `api()` throws it as text.

## Demo mode
`NEXT_PUBLIC_DESK_ADAPTER=mock` answers from `lib/demo-data.ts`. A new route needs a demo answer there (GET in `route()`, POST in `mutate()`), or the screen dead-ends in demo.
