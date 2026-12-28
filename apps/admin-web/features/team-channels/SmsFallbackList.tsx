"use client";

import { UserAvatar } from "@/components/user-avatar/UserAvatar";
import { useEffect, useState } from "react";
import type { TeamPerson } from "./types";

type Draft = { phone: string; enabled: boolean };

export function SmsFallbackList({
  people,
  canEdit,
  onSave,
}: {
  people: TeamPerson[];
  canEdit: boolean;
  onSave: (person: TeamPerson, phone: string, enabled: boolean) => void;
}) {
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});

  useEffect(() => {
    setDrafts(Object.fromEntries(people.map((person) => [person.id, { phone: person.phone, enabled: person.sms_fallback_enabled }])));
  }, [people]);

  return (
    <div data-sms-fallback>
      <h3 className="text-sm font-semibold">Text fallback</h3>
      <p className="mt-1 text-xs text-muted">
        When someone is mentioned, a teammate with this on gets a short text and can reply into the thread.
      </p>
      <ul className="mt-3 space-y-2">
        {people.map((person) => {
          const draft = drafts[person.id] ?? { phone: person.phone, enabled: person.sms_fallback_enabled };
          return (
            <li key={person.id} className="rounded-2xl bg-ink/[0.06] px-3 py-2.5 text-sm">
              <div className="flex items-center gap-2">
                <span className="grid h-8 w-8 shrink-0 place-items-center overflow-hidden rounded-full border border-ink/15 text-[10px] font-semibold">
                  <UserAvatar name={person.full_name} avatarUrl={person.avatar_url} />
                </span>
                <div className="font-medium">{person.full_name}</div>
              </div>
              <p className="text-xs text-muted">
                @{person.handle} · {person.department || person.role}
              </p>
              {canEdit ? (
                <form
                  className="mt-2 flex flex-wrap items-center gap-2"
                  onSubmit={(event) => {
                    event.preventDefault();
                    onSave(person, draft.phone, draft.enabled);
                  }}
                >
                  <label className="text-xs">
                    Mobile
                    <input
                      aria-label={`Mobile for ${person.full_name}`}
                      value={draft.phone}
                      onChange={(event) => setDrafts((current) => ({ ...current, [person.id]: { ...draft, phone: event.target.value } }))}
                      className="ml-2 rounded-xl border border-line bg-transparent px-2 py-1"
                    />
                  </label>
                  <label className="flex items-center gap-1 text-xs">
                    <input
                      type="checkbox"
                      aria-label={`Text fallback for ${person.full_name}`}
                      checked={draft.enabled}
                      onChange={(event) =>
                        setDrafts((current) => ({ ...current, [person.id]: { ...draft, enabled: event.target.checked } }))
                      }
                    />
                    Text fallback
                  </label>
                  <button type="submit" className="rounded-full bg-accent-strong px-3 py-1 text-xs text-white">
                    Save
                  </button>
                </form>
              ) : (
                <p className="mt-1 text-xs text-muted">{person.sms_fallback_enabled ? "Text fallback on" : "Text fallback off"}</p>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
