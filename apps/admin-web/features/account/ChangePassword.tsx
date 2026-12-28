"use client";

import { api } from "@/lib/api";
import { useState } from "react";
import { passwordProblem, problemText } from "./view";

const FIELD = "mt-1 min-h-10 w-full rounded-xl border border-line glass-card px-3 text-sm";

/** Lets the signed-in person pick a new password. Needs the current one, so a left-open screen cannot be used to take the account. */
export function ChangePassword() {
  const [open, setOpen] = useState(false);
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [problem, setProblem] = useState("");
  const [done, setDone] = useState(false);
  const [saving, setSaving] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const found = passwordProblem(current, next, again);
    setProblem(found);
    if (found) return;
    setSaving(true);
    try {
      await api("/v1/account/password", { method: "PUT", body: JSON.stringify({ current_password: current, new_password: next }) });
      setDone(true);
      setCurrent("");
      setNext("");
      setAgain("");
      setOpen(false);
    } catch (caught) {
      setProblem(problemText(caught instanceof Error ? caught.message : ""));
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="glass-tile rounded-3xl p-5">
      <h2 className="text-base font-medium text-ink">Change my password</h2>
      <p className="text-sm text-muted">Pick a new password for your own sign-in.</p>
      {done ? <output className="mt-2 block text-sm font-medium">Password changed.</output> : null}
      {open ? (
        <form onSubmit={submit} className="mt-3 space-y-3">
          <label className="block text-sm">
            Current password
            <input
              className={FIELD}
              type="password"
              autoComplete="current-password"
              value={current}
              onChange={(e) => setCurrent(e.target.value)}
            />
          </label>
          <label className="block text-sm">
            New password (at least 10 characters, no spaces)
            <input className={FIELD} type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} />
          </label>
          <label className="block text-sm">
            New password again
            <input className={FIELD} type="password" autoComplete="new-password" value={again} onChange={(e) => setAgain(e.target.value)} />
          </label>
          {problem ? (
            <p role="alert" className="text-sm font-medium">
              {problem}
            </p>
          ) : null}
          <div className="flex gap-2">
            <button
              type="submit"
              disabled={saving}
              className="min-h-10 rounded-full bg-accent-strong px-4 text-sm font-medium text-white disabled:opacity-100"
            >
              {saving ? "Saving" : "Save password"}
            </button>
            <button type="button" onClick={() => setOpen(false)} className="min-h-10 rounded-full border border-line px-4 text-sm">
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <button
          type="button"
          onClick={() => {
            setDone(false);
            setProblem("");
            setOpen(true);
          }}
          className="mt-3 min-h-10 rounded-full bg-accent-strong px-4 text-sm font-medium text-white"
        >
          Change password
        </button>
      )}
    </section>
  );
}
