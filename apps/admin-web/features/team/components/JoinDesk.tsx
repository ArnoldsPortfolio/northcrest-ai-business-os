"use client";

import { AcceptInviteForm } from "@/features/team/components/AcceptInviteForm";
import { api } from "@/lib/api";
import { useRouter } from "next/navigation";
import { useState } from "react";

export function JoinDesk({ token }: { token: string }) {
  const router = useRouter();
  const [error, setError] = useState("");

  async function accept(input: { fullName: string; password: string }) {
    setError("");
    try {
      await api("/v1/team/accept", {
        method: "POST",
        body: JSON.stringify({ token, password: input.password, full_name: input.fullName }),
      });
      router.push("/dashboard");
    } catch {
      setError("This invitation could not be used. It may have expired or already been used.");
    }
  }

  return (
    <div className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-6">
      <AcceptInviteForm token={token} error={error} onAccept={accept} />
    </div>
  );
}
