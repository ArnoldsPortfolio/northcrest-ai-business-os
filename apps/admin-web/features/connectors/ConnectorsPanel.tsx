"use client";

import { useState } from "react";
import { CATEGORIES, filterConnectors } from "./catalog";

/** The MCP connectors we offer. Connecting is not built yet, so the button says so instead of pretending. */
export function ConnectorsPanel() {
  const [query, setQuery] = useState("");
  const shown = filterConnectors(query);
  return (
    <div className="space-y-6">
      <div>
        <h1 className="display text-4xl">Connectors</h1>
        <p className="mt-1 text-sm text-muted">Tools your assistant can work with. Pick one to bring its data and actions into this app.</p>
      </div>
      <label className="glass-tile flex items-center rounded-full px-4 py-2">
        <span className="sr-only">Search connectors</span>
        <input
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Search connectors"
          className="min-w-0 flex-1 bg-transparent text-sm outline-none focus-visible:outline-none placeholder:text-muted"
        />
      </label>
      {shown.length === 0 ? <p className="text-sm text-muted">No connector matches that search.</p> : null}
      {CATEGORIES.map((category) => {
        const items = shown.filter((item) => item.category === category);
        if (items.length === 0) return null;
        return (
          <section key={category} aria-label={category} className="space-y-3">
            <h2 className="text-xs font-semibold uppercase tracking-[0.16em] text-muted">{category}</h2>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
              {items.map((item) => (
                <article key={item.id} className="glass-tile flex flex-col justify-between gap-4 rounded-3xl p-5">
                  <div className="space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <h3 className="text-base font-medium text-ink">{item.name}</h3>
                      <span className="rounded-full border border-ink/15 px-2 py-0.5 text-xs text-muted">Not connected</span>
                    </div>
                    <p className="text-sm text-muted">{item.unlocks}</p>
                  </div>
                  <button
                    type="button"
                    disabled
                    title="Connecting is not built yet"
                    className="self-start rounded-full border border-ink/15 px-4 py-2 text-sm text-ink opacity-50"
                  >
                    Connect (coming soon)
                  </button>
                </article>
              ))}
            </div>
          </section>
        );
      })}
    </div>
  );
}
