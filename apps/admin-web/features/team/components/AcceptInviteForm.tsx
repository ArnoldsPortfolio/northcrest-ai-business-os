"use client";

import { useState } from "react";

type AcceptInput = { fullName: string; password: string };

export function AcceptInviteForm({
  token,
  error,
  onAccept,
}: {
  token: string;
  error: string;
  onAccept: (input: AcceptInput) => void;
}) {
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");

  if (!token) {
    return <p data-accept-form>This invitation link is missing or incomplete.</p>;
  }

  return (
    <form
      data-accept-form
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        onAccept({ fullName, password });
      }}
    >
      <h1 className="display text-4xl">Join the company</h1>
      <p className="text-sm text-muted">Choose a password. You will land in the same company as the person who invited you.</p>
      <label className="text-sm">
        Your name
        <input
          className="mt-1 w-full rounded-xl border border-line bg-[var(--card)] px-3 py-2"
          value={fullName}
          onChange={(event) => setFullName(event.target.value)}
        />
      </label>
      <label className="text-sm">
        Password
        <input
          type="password"
          autoComplete="new-password"
          className="mt-1 w-full rounded-xl border border-line bg-[var(--card)] px-3 py-2"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
      </label>
      {error ? <p className="text-sm">{error}</p> : null}
      <button type="submit" className="rounded-full bg-accent px-4 py-2 text-white">
        Choose password and enter
      </button>
    </form>
  );
}
