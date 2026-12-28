"use client";

import { api } from "@/lib/api";
import Link from "next/link";
import { useState } from "react";
import {
  type ApplicationFields,
  INDUSTRIES,
  TEAM_SIZES,
  WANTS,
  applicationProblem,
  blankApplication,
  friendlyApplyError,
  hasWant,
  toggleWant,
} from "./view";

const FIELD = "min-h-11 w-full rounded-xl border border-line bg-[var(--card)] px-3 text-base";
const LABEL = "block space-y-1.5 text-sm font-medium";

/** The public page where a new company can create an account now, or send details for us to set up. */
export function GetStartedScreen() {
  const [fields, setFields] = useState<ApplicationFields>(blankApplication);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const [done, setDone] = useState(false);
  const set = (key: keyof ApplicationFields, value: string) => setFields((current) => ({ ...current, [key]: value }));

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const problem = applicationProblem(fields);
    if (problem) {
      setError(problem);
      return;
    }
    setError("");
    setPending(true);
    try {
      await api("/v1/apply", { method: "POST", body: JSON.stringify(fields) });
      setDone(true);
    } catch (reason) {
      setError(friendlyApplyError(reason instanceof Error ? reason.message : ""));
    } finally {
      setPending(false);
    }
  }

  if (done) {
    return (
      <main className="mx-auto flex min-h-dvh max-w-xl flex-col justify-center gap-4 px-5 py-10">
        <h1 className="display text-4xl">Thanks, we have it.</h1>
        <p className="text-base text-muted">
          We will read what you sent and email {fields.email.trim()} to set up your system. Nothing is charged and no account is created
          until we talk.
        </p>
        <Link href="/signup" className="text-sm underline">
          Create an account now
        </Link>
        <Link href="/pricing" className="text-sm underline">
          See pricing
        </Link>
        <Link href="/login" className="text-sm underline">
          Already have an account? Sign in
        </Link>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-xl space-y-6 px-5 py-10">
      <header className="space-y-2">
        <h1 className="display text-4xl">Get started</h1>
        <p className="text-base text-muted">
          Create your account now and open your workspace, or tell us about your company and we will set it up.
        </p>
        <p>
          <Link href="/pricing" className="text-sm underline">
            Pricing
          </Link>
          {" · "}
          <Link href="/signup" className="text-sm underline">
            Create account
          </Link>
          {" · "}
          <Link href="/login" className="text-sm underline">
            Sign in
          </Link>
        </p>
      </header>
      <form onSubmit={(event) => void submit(event)} className="space-y-5" noValidate>
        <label className={LABEL}>
          Company name
          <input
            className={FIELD}
            value={fields.company_name}
            onChange={(event) => set("company_name", event.target.value)}
            autoComplete="organization"
          />
        </label>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className={LABEL}>
            Your name
            <input
              className={FIELD}
              value={fields.contact_name}
              onChange={(event) => set("contact_name", event.target.value)}
              autoComplete="name"
            />
          </label>
          <label className={LABEL}>
            Work email
            <input
              className={FIELD}
              type="email"
              value={fields.email}
              onChange={(event) => set("email", event.target.value)}
              autoComplete="email"
            />
          </label>
        </div>
        <label className={LABEL}>
          Phone (optional)
          <input
            className={FIELD}
            type="tel"
            value={fields.phone}
            onChange={(event) => set("phone", event.target.value)}
            autoComplete="tel"
          />
        </label>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className={LABEL}>
            What kind of work do you do?
            <select className={FIELD} value={fields.industry} onChange={(event) => set("industry", event.target.value)}>
              <option value="">Choose one</option>
              {INDUSTRIES.map((item) => (
                <option key={item}>{item}</option>
              ))}
            </select>
          </label>
          <label className={LABEL}>
            How big is your team?
            <select className={FIELD} value={fields.team_size} onChange={(event) => set("team_size", event.target.value)}>
              <option value="">Choose one</option>
              {TEAM_SIZES.map((item) => (
                <option key={item}>{item}</option>
              ))}
            </select>
          </label>
        </div>
        <label className={LABEL}>
          Time zone (optional)
          <input
            className={FIELD}
            value={fields.timezone}
            placeholder="For example America/Denver"
            onChange={(event) => set("timezone", event.target.value)}
          />
        </label>
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">What do you want help with?</legend>
          <div className="flex flex-wrap gap-2">
            {WANTS.map((want) => {
              const on = hasWant(fields.wants, want);
              return (
                <button
                  key={want}
                  type="button"
                  aria-pressed={on}
                  onClick={() => set("wants", toggleWant(fields.wants, want))}
                  className={`min-h-10 rounded-full border px-3 text-sm ${on ? "border-accent bg-accent-strong text-white" : "border-line"}`}
                >
                  {want}
                </button>
              );
            })}
          </div>
        </fieldset>
        <label className={LABEL}>
          What do you use today? (optional)
          <textarea
            className={`${FIELD} py-2`}
            rows={3}
            placeholder="Spreadsheets, QuickBooks, Jobber, HubSpot, a notebook…"
            value={fields.current_tools}
            onChange={(event) => set("current_tools", event.target.value)}
          />
        </label>
        {/* Hidden from people. Bots fill every field, and a filled one means nothing is saved. */}
        <div aria-hidden className="absolute -left-[9999px] h-0 w-0 overflow-hidden">
          <label>
            Website
            <input tabIndex={-1} autoComplete="off" value={fields.website} onChange={(event) => set("website", event.target.value)} />
          </label>
        </div>
        {error ? (
          <p role="alert" className="rounded-xl border border-ink/25 px-3 py-2 text-sm font-medium">
            {error}
          </p>
        ) : null}
        <button
          type="submit"
          disabled={pending}
          className="min-h-12 w-full rounded-full bg-accent-strong px-6 text-base font-medium text-white disabled:opacity-60"
        >
          {pending ? "Sending…" : "Send"}
        </button>
        <p className="text-xs text-muted">We only use this to set up your system and contact you about it.</p>
        <Link href="/signup" className="block text-center text-sm underline">
          Create account instead
        </Link>
        <Link href="/pricing" className="block text-center text-sm underline">
          See pricing
        </Link>
        <Link href="/login" className="block text-center text-sm underline">
          Already have an account? Sign in
        </Link>
      </form>
    </main>
  );
}
