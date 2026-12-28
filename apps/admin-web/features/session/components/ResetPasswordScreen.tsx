"use client";

import type { FormEvent } from "react";

export function ResetPasswordScreen({
  password,
  again,
  error,
  pending,
  done,
  missingToken,
  onPassword,
  onAgain,
  onSubmit,
}: {
  password: string;
  again: string;
  error: string;
  pending: boolean;
  done: boolean;
  missingToken: boolean;
  onPassword: (value: string) => void;
  onAgain: (value: string) => void;
  onSubmit: (event: FormEvent) => void;
}) {
  return (
    <main className="flex min-h-dvh items-center justify-center px-5 py-12">
      <div className="w-full max-w-md">
        <h1 className="display text-4xl tracking-tight">Choose a new password</h1>
        <p className="mt-2 text-base text-muted">Use at least 10 characters and no spaces.</p>
        {missingToken ? (
          <p role="alert" className="mt-8 rounded-2xl border border-line glass-card px-4 py-3 text-sm">
            This reset link is missing or incomplete. Ask for a new one.
          </p>
        ) : done ? (
          <p role="status" className="mt-8 rounded-2xl border border-line glass-card px-4 py-3 text-sm">
            Password updated. Sign in with the new password.
          </p>
        ) : (
          <form onSubmit={onSubmit} className="mt-8 space-y-5">
            <label className="block text-sm font-medium">
              New password
              <input
                type="password"
                autoComplete="new-password"
                required
                value={password}
                onChange={(event) => onPassword(event.target.value)}
                className="mt-2 min-h-12 w-full rounded-2xl border border-line glass-card px-4 text-base font-normal"
              />
            </label>
            <label className="block text-sm font-medium">
              New password again
              <input
                type="password"
                autoComplete="new-password"
                required
                value={again}
                onChange={(event) => onAgain(event.target.value)}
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
              {pending ? "Saving…" : "Save password"}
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
