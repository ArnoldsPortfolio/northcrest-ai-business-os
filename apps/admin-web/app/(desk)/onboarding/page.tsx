"use client";

import { api } from "@/lib/api";
import { useEffect, useState } from "react";

const steps = [
  "Tenant and owner exist",
  "Row-level security is on",
  "Home-services pack loaded",
  "Mock number recorded",
  "Test text can be simulated from the inbox",
];

export default function OnboardingPage() {
  const [live, setLive] = useState<boolean | null>(null);

  useEffect(() => {
    api<{ go_live: boolean }>("/v1/settings").then((row) => setLive(row.go_live));
  }, []);

  return (
    <div>
      <h1 className="display mb-2 text-4xl">Onboarding</h1>
      <p className="mb-4 text-sm opacity-70">{live ? "Summit Peak is marked live for the local demo." : "Go-live flag is still off."}</p>
      <ol className="space-y-2">
        {steps.map((step) => (
          <li key={step} className="rounded-2xl border border-line bg-[var(--card)] px-4 py-3 text-sm">
            {step}
          </li>
        ))}
      </ol>
    </div>
  );
}
