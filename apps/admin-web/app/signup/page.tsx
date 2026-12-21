"use client";

import { SignUpScreen } from "@/features/session/components/SignUpScreen";
import { blankSignupFields, signupError, signupProblem } from "@/features/session/signup-form";
import { api } from "@/lib/api";
import { useRouter } from "next/navigation";
import { useState } from "react";

export default function SignupPage() {
  const router = useRouter();
  const [fields, setFields] = useState(blankSignupFields);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const problem = signupProblem(fields);
    if (problem) {
      setError(problem);
      return;
    }
    setError("");
    setPending(true);
    try {
      await api("/v1/auth/signup", { method: "POST", body: JSON.stringify(fields) });
      router.push("/");
    } catch (reason) {
      setError(signupError(reason));
      setPending(false);
    }
  }

  return (
    <SignUpScreen
      fields={fields}
      error={error}
      pending={pending}
      onChange={(key, value) => setFields((current) => ({ ...current, [key]: value }))}
      onSubmit={(event) => void submit(event)}
    />
  );
}
