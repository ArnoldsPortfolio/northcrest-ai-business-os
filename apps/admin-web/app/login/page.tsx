"use client";

import { blankLoginFields } from "@/features/session/blank-login";
import { SignInScreen } from "@/features/session/components/SignInScreen";
import { signInError } from "@/features/session/sign-in-message";
import { api } from "@/lib/api";
import { useRouter } from "next/navigation";
import { useState } from "react";

export default function LoginPage() {
  const router = useRouter();
  const [fields, setFields] = useState(blankLoginFields);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    if (!fields.email.trim() || !fields.password) {
      setError("Enter the email and password for your company.");
      return;
    }
    setPending(true);
    try {
      await api("/v1/session/login", { method: "POST", body: JSON.stringify(fields) });
      router.push("/dashboard");
    } catch (reason) {
      setError(signInError(reason));
      setPending(false);
    }
  }

  return (
    <SignInScreen
      fields={fields}
      error={error}
      pending={pending}
      onChange={(key, value) => setFields((current) => ({ ...current, [key]: value }))}
      onSubmit={(event) => void submit(event)}
    />
  );
}
