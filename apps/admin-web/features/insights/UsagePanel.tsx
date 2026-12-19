"use client";

import { api } from "@/lib/api";
import { useEffect, useState } from "react";
import { type ModelUsage, tokenText, usageLine } from "./view";

/** Measured model use for the last 7 days. Token counts only, no message text. */
export function UsagePanel() {
  const [usage, setUsage] = useState<ModelUsage | null>(null);
  useEffect(() => {
    api<ModelUsage>("/v1/insights/model-usage?days=7")
      .then(setUsage)
      .catch(() => undefined);
  }, []);
  if (!usage) return null;
  return (
    <section aria-label="Model use" className="space-y-2">
      <h2 className="text-sm font-semibold">Model use, last {usage.days} days</h2>
      <div className="glass-tile rounded-2xl p-4 text-sm">
        <p className="font-medium text-ink">{usageLine(usage)}</p>
        {usage.by_kind.length > 0 ? (
          <ul className="mt-2 space-y-1 text-xs text-muted">
            {usage.by_kind.map((row) => (
              <li key={row.kind}>
                {row.kind === "followups" ? "Suggested next steps" : "Replies"}: {row.calls} calls, {tokenText(row.prompt_tokens)} in,{" "}
                {tokenText(row.completion_tokens)} out
              </li>
            ))}
          </ul>
        ) : null}
      </div>
    </section>
  );
}
