"use client";

import { Hexagon } from "lucide-react";
import type { FormEvent } from "react";
import type { SignupFields } from "../signup-form";

const PROMISES = ["New leads get an answer", "The day stays on one schedule", "You can see what is waiting"];

export function SignUpScreen({
  fields,
  error,
  pending,
  onChange,
  onSubmit,
}: {
  fields: SignupFields;
  error: string;
  pending: boolean;
  onChange: (key: keyof SignupFields, value: string) => void;
  onSubmit: (event: FormEvent) => void;
}) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-[minmax(0,1.08fr)_minmax(24rem,0.92fr)]">
      <section className="hidden flex-col justify-between bg-ink px-12 py-14 text-paper lg:flex xl:px-16">
        <BrandMark light />
        <div className="max-w-lg">
          <h2 className="display text-5xl leading-[1.05] tracking-tight">The desk for people who run a home-services company.</h2>
          <ul className="mt-8 space-y-3 text-sm text-paper/80">
            {PROMISES.map((line) => (
              <li key={line} className="flex items-center gap-3">
                <span className="h-px w-6 bg-paper/40" aria-hidden />
                {line}
              </li>
            ))}
          </ul>
        </div>
        <p className="text-sm text-paper/70">North Crest</p>
      </section>
      <main className="flex items-center justify-center px-5 py-12 sm:px-10 md:py-16">
        <div className="w-full max-w-md">
          <div className="mb-10 lg:hidden">
            <BrandMark />
          </div>
          <h1 className="display text-4xl tracking-tight">Create account</h1>
          <p className="mt-2 text-base text-muted">Your name, company, email, and a password. You land in your own workspace.</p>
          <form onSubmit={onSubmit} className="mt-8 space-y-5" noValidate>
            <Field
              label="Your name"
              type="text"
              autoComplete="name"
              value={fields.full_name}
              onChange={(value) => onChange("full_name", value)}
            />
            <Field
              label="Company name"
              type="text"
              autoComplete="organization"
              value={fields.company_name}
              onChange={(value) => onChange("company_name", value)}
            />
            <Field label="Email" type="email" autoComplete="username" value={fields.email} onChange={(value) => onChange("email", value)} />
            <Field
              label="Password"
              type="password"
              autoComplete="new-password"
              value={fields.password}
              onChange={(value) => onChange("password", value)}
            />
            <p className="text-sm text-muted">Use at least 10 characters and no spaces.</p>
            {error ? (
              <p role="alert" className="rounded-2xl border border-line glass-card px-4 py-3 text-sm">
                {error}
              </p>
            ) : null}
            <button
              type="submit"
              disabled={pending}
              className="min-h-12 w-full rounded-full bg-accent-strong px-4 text-base font-medium text-white disabled:opacity-60"
            >
              {pending ? "Creating account…" : "Create account"}
            </button>
          </form>
          <a href="/login" className="mt-4 block text-center text-sm underline">
            Already have an account? Sign in
          </a>
          <a href="/forgot-password" className="mt-3 block text-center text-sm underline">
            Forgot password?
          </a>
          <a href="/get-started" className="mt-3 block text-center text-sm underline">
            Prefer we set it up? Get started
          </a>
          <a href="/pricing" className="mt-3 block text-center text-sm underline">
            See pricing
          </a>
          <p className="mt-10 text-sm text-muted">North Crest keeps each company's work separate.</p>
        </div>
      </main>
    </div>
  );
}

function BrandMark({ light = false }: { light?: boolean }) {
  const mark = light ? "bg-paper text-ink" : "bg-accent-strong text-white";
  return (
    <div className="flex items-center gap-3">
      <span className={`grid h-11 w-11 place-items-center rounded-2xl ${mark}`}>
        <Hexagon size={18} strokeWidth={2.4} aria-hidden />
      </span>
      <span className="display text-xl tracking-tight">North Crest</span>
    </div>
  );
}

function Field({
  label,
  type,
  autoComplete,
  value,
  onChange,
}: {
  label: string;
  type: string;
  autoComplete: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <label className="block text-sm font-medium">
      {label}
      <input
        type={type}
        autoComplete={autoComplete}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="mt-2 min-h-12 w-full rounded-2xl border border-line glass-card px-4 text-base font-normal"
      />
    </label>
  );
}
