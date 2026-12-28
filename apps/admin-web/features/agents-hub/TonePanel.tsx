"use client";

import { useState } from "react";
import type { HubAgent } from "./agents";
import type { Personality, TonePreset } from "./types";

const PRESETS: { id: TonePreset; label: string }[] = [
  { id: "warmer", label: "Warmer" },
  { id: "more_formal", label: "More formal" },
  { id: "more_casual", label: "More casual" },
];

export function TonePanel({
  agent,
  profile,
  canEdit,
  pending,
  error,
  onPreset,
  onDescribe,
  onClose,
}: {
  agent: HubAgent;
  profile: Personality;
  canEdit: boolean;
  pending: boolean;
  error: string;
  onPreset: (preset: TonePreset) => void;
  onDescribe: (summary: string) => void;
  onClose: () => void;
}) {
  const [descriptor, setDescriptor] = useState(profile.roleSummary);
  return (
    <section aria-label={`${agent.title} tone`} className="glass-tile rounded-3xl p-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-ink">{agent.title}</h2>
          <p className="font-serif text-base italic text-ink">{profile.roleSummary}</p>
        </div>
        <button type="button" className="text-sm text-muted" onClick={onClose}>
          Close
        </button>
      </div>
      <p className="mt-3 text-sm text-muted">{agent.blurb}</p>
      <p className="mt-3 text-xs text-muted">
        Formality {profile.formality} of 5 · Warmth {profile.energy} of 5
      </p>
      {canEdit ? (
        <>
          <div className="mt-4 flex flex-wrap gap-2">
            {PRESETS.map((preset) => (
              <button
                key={preset.id}
                type="button"
                disabled={pending}
                className="rounded-full border border-ink/15 bg-ink/10 px-3 py-1.5 text-sm text-ink disabled:opacity-50"
                onClick={() => onPreset(preset.id)}
              >
                {preset.label}
              </button>
            ))}
          </div>
          <form
            className="mt-3 flex gap-2"
            onSubmit={(event) => {
              event.preventDefault();
              onDescribe(descriptor);
            }}
          >
            <label className="sr-only" htmlFor="agent-descriptor">
              Short descriptor
            </label>
            <input
              id="agent-descriptor"
              value={descriptor}
              maxLength={80}
              onChange={(event) => setDescriptor(event.target.value)}
              className="min-w-0 flex-1 rounded-full border border-ink/15 bg-transparent px-3 py-2 text-sm text-ink"
              placeholder="Short descriptor"
            />
            <button
              type="submit"
              disabled={pending || descriptor.trim() === ""}
              className="rounded-full bg-accent-strong px-3 py-2 text-sm text-white"
            >
              Save
            </button>
          </form>
        </>
      ) : (
        <p className="mt-3 text-sm text-muted">Only the owner can tune this voice.</p>
      )}
      {error ? <p className="mt-2 text-sm text-muted">{error}</p> : null}
    </section>
  );
}
