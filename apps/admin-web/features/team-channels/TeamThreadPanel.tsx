"use client";

import { useEffect, useState } from "react";
import { TeamThreadCard } from "./TeamThreadCard";
import { explain, loadChannels } from "./api";
import type { TeamPerson } from "./types";
import { useTeamThread } from "./use-thread";

const HINT = "Mention Sales, Dispatch, Billing, or a field tech. Replies by text show up here.";

export function TeamThreadPanel({ entityType, entityId, title }: { entityType: "customer" | "job"; entityId: string; title: string }) {
  const thread = useTeamThread(entityType, entityId);
  const [people, setPeople] = useState<TeamPerson[]>([]);
  const [draft, setDraft] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    loadChannels()
      .then((desk) => setPeople(desk.people))
      .catch((reason: unknown) => setNotice(explain(reason)));
  }, []);

  async function send() {
    setNotice("");
    try {
      await thread.send(draft);
      setDraft("");
    } catch (reason) {
      setNotice(explain(reason));
    }
  }

  return (
    <TeamThreadCard
      title={`Team thread · ${title}`}
      hint={HINT}
      messages={thread.messages}
      draft={draft}
      people={people.map((person) => ({ handle: person.handle, fullName: person.full_name }))}
      notice={notice || thread.error}
      onDraft={setDraft}
      onSend={() => void send()}
    />
  );
}
