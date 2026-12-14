"use client";

import { blankLoginFields } from "@/features/session/blank-login";
import { api } from "@/lib/api";
import { useRouter } from "next/navigation";
import { useState } from "react";

export default function LoginPage() {
  const router = useRouter();
  const [fields, setFields] = useState(blankLoginFields);
  const [error, setError] = useState("");

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    try {
      await api("/v1/session/login", { method: "POST", body: JSON.stringify(fields) });
      router.push("/dashboard");
    } catch {
      setError("Those credentials were not accepted.");
    }
  }

  return (
    <div className="grid min-h-screen md:grid-cols-2">
      <section className="hidden flex-col justify-between bg-ink p-12 text-paper md:flex">
        <p className="display text-5xl leading-tight">The operating desk for a home-services company.</p>
        <p className="max-w-md text-sm opacity-80">
          Local demo. Telephony is mocked. Recording stays off until counsel supplies a disclosure.
        </p>
      </section>
      <form onSubmit={submit} className="flex flex-col justify-center gap-4 px-8 py-16 md:px-16">
        <h1 className="display text-4xl">Sign in</h1>
        <label className="text-sm">
          Email
          <input
            type="email"
            autoComplete="username"
            className="mt-1 w-full rounded-xl border border-line bg-[var(--card)] px-3 py-2"
            value={fields.email}
            onChange={(event) => setFields((current) => ({ ...current, email: event.target.value }))}
          />
        </label>
        <label className="text-sm">
          Password
          <input
            type="password"
            autoComplete="current-password"
            className="mt-1 w-full rounded-xl border border-line bg-[var(--card)] px-3 py-2"
            value={fields.password}
            onChange={(event) => setFields((current) => ({ ...current, password: event.target.value }))}
          />
        </label>
        {error ? <p className="text-sm text-ink">{error}</p> : null}
        <button type="submit" className="rounded-full bg-ink px-4 py-2 text-paper">
          Enter the desk
        </button>
      </form>
    </div>
  );
}
