"use client";

import { TextingPanel } from "@/features/intake/TextingPanel";
import { VoicePanel } from "@/features/intake/VoicePanel";
import Link from "next/link";
import { useState } from "react";
import { NumberOnboarding } from "./NumberOnboarding";

const TABS = [
  { id: "number", label: "Get a number" },
  { id: "texting", label: "Texting" },
  { id: "voice", label: "Phone receptionist" },
] as const;

export type PhoneSmsTab = (typeof TABS)[number]["id"];

/** Settings home for the sending number, carrier registration, texts, and the receptionist. */
export function PhoneSmsHub({ initial = "number" }: { initial?: PhoneSmsTab }) {
  const [tab, setTab] = useState<PhoneSmsTab>(initial);
  return (
    <div className="max-w-3xl space-y-5">
      <Link href="/settings" className="inline-flex min-h-10 items-center text-xs text-muted underline">
        Back to Settings
      </Link>
      <div>
        <h1 className="display text-4xl">Phone & SMS</h1>
        <p className="mt-1 text-sm text-muted">
          Get a local or toll-free number, file carrier registration, then keep the existing texting and receptionist settings here.
        </p>
      </div>
      <div role="tablist" aria-label="Phone and SMS" className="flex flex-wrap gap-2">
        {TABS.map((item) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={tab === item.id}
            className={`rounded-full px-4 py-2 text-sm ${tab === item.id ? "bg-accent-strong text-white" : "border border-ink/15 text-ink hover:bg-ink/5"}`}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>
      {tab === "number" ? <NumberOnboarding /> : null}
      {tab === "texting" ? <TextingPanel /> : null}
      {tab === "voice" ? <VoicePanel /> : null}
    </div>
  );
}
