"use client";

import { useCallback, useEffect, useState } from "react";
import { explain, loadMessages, postMessage } from "./api";
import type { TeamMessage } from "./types";

export function useTeamThread(entityType: string, entityId: string | null) {
  const [messages, setMessages] = useState<TeamMessage[]>([]);
  const [error, setError] = useState("");

  const reload = useCallback(async () => {
    if (!entityId) return;
    try {
      const body = await loadMessages(entityType, entityId);
      setMessages(body.messages);
      setError("");
    } catch (reason) {
      setError(explain(reason));
    }
  }, [entityId, entityType]);

  useEffect(() => {
    setMessages([]);
    void reload();
  }, [reload]);

  useEffect(() => {
    if (!entityId) return;
    const timer = setInterval(() => void reload(), 10_000);
    return () => clearInterval(timer);
  }, [entityId, reload]);

  const send = useCallback(
    async (draft: string) => {
      const body = draft.trim();
      if (!entityId || !body) return;
      await postMessage(entityType, entityId, body);
      await reload();
    },
    [entityId, entityType, reload],
  );

  return { messages, error, send };
}
