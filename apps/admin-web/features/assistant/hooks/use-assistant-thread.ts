"use client";

import { useEffect, useState } from "react";
import type { AssistantPort } from "../ports";
import type { AssistantStatus, Suggestion, ThreadDetail } from "../types";
import { appendTurn, loadAssistant } from "../view-models";

export function useAssistantThread(port: AssistantPort, enabled: boolean) {
  const [detail, setDetail] = useState<ThreadDetail | null>(null);
  const [status, setStatus] = useState<AssistantStatus | null>(null);
  const [suggestions, setSuggestions] = useState<Suggestion[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(enabled);
  const [sending, setSending] = useState(false);
  const [draft, setDraft] = useState("");

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;
    setLoading(true);
    loadAssistant(port)
      .then((loaded) => {
        if (cancelled) return;
        setDetail(loaded.detail);
        setStatus(loaded.status);
        setSuggestions(loaded.suggestions);
        setError("");
      })
      .catch((reason: Error) => {
        if (!cancelled) setError(reason.message || "The Personal Assistant Agent could not load.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [enabled, port]);

  async function send() {
    const text = draft.trim();
    if (!text || !detail || sending) return;
    setSending(true);
    setDraft("");
    try {
      const turn = await port.sendMessage(detail.thread.id, text);
      const nextStatus = await port.status();
      setDetail(appendTurn(detail, text, turn));
      setSuggestions(turn.suggestions);
      setStatus(nextStatus);
      setError("");
    } catch (reason) {
      setDraft(text);
      setError(reason instanceof Error ? reason.message : "The message was not sent.");
    } finally {
      setSending(false);
    }
  }

  return { detail, status, suggestions, error, loading, sending, draft, setDraft, send };
}
