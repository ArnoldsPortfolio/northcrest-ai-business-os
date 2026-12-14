"use client";

import { beginSpokenTurn, speakReply } from "@/features/assistant/chat-voice";
import type { AssistantPort } from "@/features/assistant/ports";
import type { AssistantStatus, Suggestion, ThreadDetail, ThreadSummary } from "@/features/assistant/types";
import { appendTurn } from "@/features/assistant/view-models";
import type { ReplyPlayback } from "@/features/assistant/voice/types";
import { useEffect, useRef, useState } from "react";

export function useAgentChat(port: AssistantPort, agentKey: string, playback?: ReplyPlayback) {
  const playbackRef = useRef(playback);
  playbackRef.current = playback;
  const agentRef = useRef(agentKey);
  agentRef.current = agentKey;
  const [threads, setThreads] = useState<ThreadSummary[]>([]);
  const [detail, setDetail] = useState<ThreadDetail | null>(null);
  const [status, setStatus] = useState<AssistantStatus | null>(null);
  const [suggestions, setSuggestions] = useState<Suggestion[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [draft, setDraft] = useState("");
  const detailRef = useRef(detail);
  detailRef.current = detail;
  const sendingRef = useRef(false);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setDraft("");
    loadDesk(port, agentKey)
      .then((loaded) => {
        if (cancelled) return;
        setThreads(loaded.threads);
        setDetail(loaded.detail);
        setStatus(loaded.status);
        setSuggestions(loaded.suggestions);
        setError("");
      })
      .catch((reason: Error) => {
        if (!cancelled) setError(reason.message || "This agent could not load.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [agentKey, port]);

  async function deliver(text: string, modality: "text" | "voice") {
    const cleaned = text.trim();
    const current = detailRef.current;
    const keyAtSend = agentRef.current;
    if (!cleaned || !current || sendingRef.current) return;
    sendingRef.current = true;
    setSending(true);
    if (modality === "text") setDraft("");
    beginSpokenTurn(playbackRef.current);
    try {
      const turn = await port.sendMessage(current.thread.id, cleaned, modality);
      if (agentRef.current !== keyAtSend) return;
      speakReply(playbackRef.current, turn.reply.body);
      const nextStatus = await port.status();
      setDetail(appendTurn(current, cleaned, turn, modality));
      setSuggestions(turn.suggestions);
      setStatus(nextStatus);
      setError("");
      const listed = await port.listThreads(keyAtSend);
      if (agentRef.current === keyAtSend) setThreads(listed);
    } catch (reason) {
      if (modality === "text") setDraft(cleaned);
      setError(reason instanceof Error ? reason.message : "The message was not sent.");
    } finally {
      sendingRef.current = false;
      setSending(false);
    }
  }

  async function send() {
    await deliver(draft, "text");
  }

  async function sendChoice(text: string) {
    await deliver(text, "text");
  }

  async function sendVoice(text: string) {
    await deliver(text, "voice");
  }

  async function startNew() {
    const key = agentRef.current;
    const created = await port.createThread("text", key);
    const listed = await port.listThreads(key);
    if (agentRef.current !== key) return;
    setThreads(listed.some((item) => item.id === created.id) ? listed : [created, ...listed]);
    setDetail({ thread: created, messages: [] });
    setDraft("");
    setError("");
  }

  async function openThread(id: string) {
    if (detailRef.current?.thread.id === id) return;
    const key = agentRef.current;
    const next = await port.getThread(id);
    if (agentRef.current !== key) return;
    setDetail(next);
    setDraft("");
    setError("");
  }

  async function renameThread(id: string, title: string) {
    const key = agentRef.current;
    const saved = await port.renameThread(id, title);
    if (agentRef.current !== key) return;
    setThreads((current) => current.map((item) => (item.id === saved.id ? saved : item)));
    setDetail((current) => {
      if (!current || current.thread.id !== saved.id) return current;
      return { ...current, thread: saved };
    });
  }

  async function deleteThread(id: string) {
    const key = agentRef.current;
    await port.deleteThread(id);
    if (agentRef.current !== key) return;
    const listed = await port.listThreads(key);
    if (detailRef.current?.thread.id !== id) {
      setThreads(listed);
      return;
    }
    await openAfterDelete(port, key, listed, setThreads, setDetail, setDraft);
  }

  return {
    threads,
    detail,
    status,
    suggestions,
    error,
    loading,
    sending,
    draft,
    setDraft,
    send,
    sendChoice,
    sendVoice,
    startNew,
    openThread,
    renameThread,
    deleteThread,
  };
}

async function loadDesk(port: AssistantPort, agentKey: string) {
  const status = await port.status();
  const listed = await port.listThreads(agentKey);
  const suggestions = await port.listSuggestions();
  const summary = listed[0] ?? (await port.createThread("text", agentKey));
  const threads = listed.length > 0 ? listed : [summary];
  const detail = await port.getThread(summary.id);
  return { status, threads, suggestions, detail };
}

async function openAfterDelete(
  port: AssistantPort,
  agentKey: string,
  listed: ThreadSummary[],
  setThreads: (threads: ThreadSummary[]) => void,
  setDetail: (detail: ThreadDetail) => void,
  setDraft: (draft: string) => void,
) {
  if (listed.length === 0) {
    const created = await port.createThread("text", agentKey);
    setThreads([created]);
    setDetail({ thread: created, messages: [] });
    setDraft("");
    return;
  }
  setThreads(listed);
  setDetail(await port.getThread(listed[0].id));
  setDraft("");
}
