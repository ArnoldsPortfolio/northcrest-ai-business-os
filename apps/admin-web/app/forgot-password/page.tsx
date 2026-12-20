"use client";

import { ForgotPasswordScreen } from "@/features/session/components/ForgotPasswordScreen";
import { api } from "@/lib/api";
import { useState } from "react";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const [done, setDone] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    if (!email.trim()) {
      setError("Enter the email for your company sign-in.");
      return;
    }
    setPending(true);
    try {
      await api("/v1/auth/forgot-password", { method: "POST", body: JSON.stringify({ email }) });
      setDone(true);
    } catch (reason) {
      const raw = reason instanceof Error ? reason.message : "";
      const text = raw.toLowerCase();
      if (text.includes("failed to fetch") || text.includes("networkerror") || text.includes("load failed")) {
        setError("We couldn't reach North Crest. Check your connection and try again.");
      } else if (text.includes("too many") || raw.includes("429")) {
        setError("Too many attempts. Wait a bit and try again.");
      } else {
        setError("Could not send a reset link. Try again in a moment.");
      }
    } finally {
      setPending(false);
    }
  }

  return (
    <ForgotPasswordScreen
      email={email}
      error={error}
      pending={pending}
      done={done}
      onEmail={setEmail}
      onSubmit={(event) => void submit(event)}
    />
  );
}
