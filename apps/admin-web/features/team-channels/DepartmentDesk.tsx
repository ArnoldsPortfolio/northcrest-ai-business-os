"use client";

import { useSession } from "@/features/shell/session-context";
import { type FormEvent, useEffect, useState } from "react";
import { ChannelSwitcher } from "./ChannelSwitcher";
import { SmsFallbackList } from "./SmsFallbackList";
import { TeamThreadCard } from "./TeamThreadCard";
import { createChannel, explain, loadChannels, saveSmsFallback } from "./api";
import type { TeamChannel, TeamPerson } from "./types";
import { useTeamThread } from "./use-thread";

export function DepartmentDesk() {
  const { session } = useSession();
  const [channels, setChannels] = useState<TeamChannel[]>([]);
  const [people, setPeople] = useState<TeamPerson[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [draft, setDraft] = useState("");
  const [name, setName] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const thread = useTeamThread("channel", selectedId || null);

  useEffect(() => {
    loadChannels()
      .then((desk) => {
        setChannels(desk.channels);
        setPeople(desk.people);
        setSelectedId((current) => current || desk.channels[0]?.id || "");
        setError("");
      })
      .catch((reason: unknown) => setError(explain(reason)));
  }, []);

  const selected = channels.find((channel) => channel.id === selectedId);

  async function send() {
    setNotice("");
    try {
      await thread.send(draft);
      setDraft("");
    } catch (reason) {
      setNotice(explain(reason));
    }
  }

  async function addChannel(event: FormEvent) {
    event.preventDefault();
    setNotice("");
    try {
      const created = await createChannel(name);
      setChannels((current) => [...current, created]);
      setSelectedId(created.id);
      setName("");
    } catch (reason) {
      setNotice(explain(reason));
    }
  }

  async function savePerson(person: TeamPerson, phone: string, enabled: boolean) {
    setNotice("");
    try {
      const saved = await saveSmsFallback(person.id, phone, enabled);
      setPeople((current) =>
        current.map((row) =>
          row.id === person.id ? { ...row, phone: saved.phone, sms_fallback_enabled: saved.sms_fallback_enabled } : row,
        ),
      );
    } catch (reason) {
      setNotice(explain(reason));
    }
  }

  if (error) return <p className="text-sm text-muted">{error}</p>;
  return (
    <section className="glass-tile space-y-4 rounded-3xl p-4">
      <header>
        <h2 className="text-sm font-semibold">Department channels</h2>
        <p className="mt-1 text-xs text-muted">
          Sales, dispatch, field, and billing. Mention a teammate and their reply can come back by text.
        </p>
      </header>
      <ChannelSwitcher channels={channels} selectedId={selectedId} onSelect={setSelectedId} />
      {selected ? (
        <TeamThreadCard
          title={`#${selected.slug}`}
          hint="Office notes stay in the company. A text reply is marked via SMS."
          messages={thread.messages}
          draft={draft}
          people={people.map((person) => ({ handle: person.handle, fullName: person.full_name }))}
          notice={notice || thread.error}
          onDraft={setDraft}
          onSend={() => void send()}
        />
      ) : null}
      {session.role === "owner" ? (
        <form className="flex flex-wrap items-end gap-2" onSubmit={(event) => void addChannel(event)}>
          <label className="text-sm">
            New channel
            <input
              aria-label="New channel"
              value={name}
              onChange={(event) => setName(event.target.value)}
              className="ml-2 rounded-xl border border-line bg-transparent px-3 py-1"
            />
          </label>
          <button type="submit" className="rounded-full border border-ink/25 px-3 py-1 text-sm text-ink">
            Add channel
          </button>
        </form>
      ) : null}
      <SmsFallbackList
        people={people}
        canEdit={session.role === "owner"}
        onSave={(person, phone, enabled) => void savePerson(person, phone, enabled)}
      />
    </section>
  );
}
