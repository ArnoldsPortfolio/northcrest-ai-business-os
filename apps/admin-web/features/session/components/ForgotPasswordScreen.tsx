"use client";

import type { FormEvent } from "react";

export function ForgotPasswordScreen({
  email,
  error,
  pending,
  done,
  onEmail,
  onSubmit,
}: {
  email: string;
  error: string;
  pending: boolean;
  done: boolean;
  onEmail: (value: string) => void;
  onSubmit: (event: FormEvent) => void;
}) {
  return (
    <main className="flex min-h-dvh items-center justify-center px-5 py-12">
      <div className="w-full max-w-md">
        <h1 className="display text-4xl tracking-tight">Forgot password</h1>
        <p className="mt-2 text-base text-muted">Enter the email for your company sign-in. If it is on file, we will send a reset link.</p>
        {done ? (
          <p role="status" className="mt-8 rounded-2xl border border-line glass-card px-4 py-3 text-sm">
            If that email is on file, we sent a reset link.
          </p>
        ) : (
          <form onSubmit={onSubmit} className="mt-8 space-y-5">
            <label className="block text-sm font-medium">
              Email
              <input
                type="email"
                autoComplete="username"
                required
                value={email}
                onChange={(event) => onEmail(event.target.value)}
                className="mt-2 min-h-12 w-full rounded-2xl border border-line glass-card px-4 text-base font-normal"
              />
            </label>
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
              {pending ? "Sending…" : "Send reset link"}
            </button>
          </form>
        )}
        <a href="/login" className="mt-6 block text-center text-sm underline">
          Back to sign in
        </a>
      </div>
    </main>
  );
}
