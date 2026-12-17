"use client";

import { api } from "@/lib/api";
import { useResource } from "@/lib/use-resource";
import { useState } from "react";
import { ServicesPanel } from "./ServicesPanel";

type Provider = {
  id: string;
  name: string;
  purpose: string;
  ready: boolean;
  env: { name: string; set: boolean; optional: boolean }[];
  urls: { label: string; value: string }[];
  steps: string[];
};

const button = "rounded-full border border-ink/15 px-3 py-1 text-xs text-ink hover:bg-ink/5";

/** What each outside account still needs, checked live. Shows variable names only, never their values. */
export function SetupChecklist() {
  const board = useResource<{ items: Provider[] }>(() => api("/v1/setup/status"), "setup");
  const [copied, setCopied] = useState("");

  async function copy(value: string) {
    await navigator.clipboard?.writeText(value);
    setCopied(value);
  }

  return (
    <div className="max-w-3xl space-y-5">
      <div>
        <h1 className="display text-4xl">Connect your accounts</h1>
        <p className="mt-1 text-sm text-muted">
          Texting, phone calls, card payments, lead sources, CRMs, QuickBooks and your bank each need an account outside this app. Here is
          what is done and what is left.
        </p>
      </div>
      <ServicesPanel />
      {board.status === "error" ? (
        <p className="text-sm text-muted">This could not load. Only an owner or a dispatcher can see it.</p>
      ) : null}
      {board.data?.items.map((item) => (
        <article key={item.id} className="glass-tile space-y-3 rounded-3xl p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-medium text-ink">{item.name}</h2>
            <span className="rounded-full border border-ink/15 px-2 py-0.5 text-xs text-muted">{item.ready ? "Ready" : "Not set up"}</span>
          </div>
          <p className="text-sm text-muted">{item.purpose}</p>
          <ol className="list-decimal space-y-1 pl-5 text-sm text-ink">
            {item.steps.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-[0.16em] text-muted">Railway variables</h3>
            <ul className="mt-1 space-y-1 text-sm">
              {item.env.map((entry) => (
                <li key={entry.name} className="flex items-center justify-between gap-2">
                  <code className="min-w-0 break-all text-xs">{entry.name}</code>
                  <span className="text-xs text-muted">{entry.set ? "Set" : entry.optional ? "Optional" : "Missing"}</span>
                </li>
              ))}
            </ul>
          </div>
          {item.urls.map((entry) => (
            <div key={entry.value} className="space-y-1">
              <p className="text-xs text-muted">{entry.label}</p>
              <div className="flex flex-wrap items-center gap-2">
                <code className="min-w-0 flex-1 break-all rounded-2xl bg-ink/5 px-3 py-2 text-xs">{entry.value}</code>
                <button type="button" className={button} onClick={() => copy(entry.value)}>
                  {copied === entry.value ? "Copied" : "Copy"}
                </button>
              </div>
            </div>
          ))}
        </article>
      ))}
      <p className="text-xs text-muted">Keys and tokens go into Railway as variables, never into this app or a chat.</p>
    </div>
  );
}
