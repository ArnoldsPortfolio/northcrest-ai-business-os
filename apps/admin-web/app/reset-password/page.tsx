"use client";

import { ResetPasswordScreen } from "@/features/session/components/ResetPasswordScreen";
import { resetPasswordProblem, resetProblemText } from "@/features/session/reset-password";
import { api } from "@/lib/api";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

function ResetForm() {
  const params = useSearchParams();
  const token = params.get("token") ?? "";
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const [done, setDone] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const problem = resetPasswordProblem(password, again);
    setError(problem);
    if (problem) return;
    setPending(true);
    try {
      await api("/v1/auth/reset-password", { method: "POST", body: JSON.stringify({ token, password }) });
      setDone(true);
    } catch (reason) {
      setError(resetProblemText(reason instanceof Error ? reason.message : ""));
    } finally {
      setPending(false);
    }
  }

  return (
    <ResetPasswordScreen
      password={password}
      again={again}
      error={error}
      pending={pending}
      done={done}
      missingToken={!token}
      onPassword={setPassword}
      onAgain={setAgain}
      onSubmit={(event) => void submit(event)}
    />
  );
}

export default function ResetPasswordPage() {
  return (
    <Suspense fallback={<p className="p-8 text-sm">Loading the reset form.</p>}>
      <ResetForm />
    </Suspense>
  );
}
