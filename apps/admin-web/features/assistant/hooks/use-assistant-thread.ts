"use client";

import { useEffect, useRef, useState } from "react";
import { beginSpokenTurn, speakReply } from "../chat-voice";
import type { AssistantPort } from "../ports";
import type { AssistantMessage, AssistantStatus, ProposedAction, Suggestion, ThreadDetail, ThreadSummary, TurnResult } from "../types";
import { appendTurn, loadAssistant } from "../view-models";
import type { ReplyPlayback } from "../voice/types";

export function useAssistantThread(port: AssistantPort, enabled: boolean, playback?: ReplyPlayback, agentKey = "personal-assistant") {
  const playbackRef = useRef(playback);
  playbackRef.current = playback;
  const [detail, setDetail] = useState<ThreadDetail | null>(null);
  const [status, setStatus] = useState<AssistantStatus | null>(null);
  const [suggestions, setSuggestions] = useState<Suggestion[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(enabled);
  const [sending, setSending] = useState(false);
  const [draft, setDraft] = useState("");
  const [live, setLive] = useState("");
  const [outboundDraft, setOutboundDraft] = useState<TurnResult["outboundDraft"]>(null);
  const [threads, setThreads] = useState<ThreadSummary[]>([]);
  const [actions, setActions] = useState<ProposedAction[]>([]);
  const [acting, setActing] = useState(false);
  const detailRef = useRef(detail);
  detailRef.current = detail;
  const actionsRef = useRef(actions);
  actionsRef.current = actions;
  const sendingRef = useRef(false);
  const agentRef = useRef(agentKey);
  agentRef.current = agentKey;

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;
    setLoading(true);
    loadAssistant(port, agentKey)
      .then((loaded) => {
        if (cancelled) return;
        setDetail(loaded.detail);
        setActions([]);
        setStatus(loaded.status);
        setSuggestions(loaded.suggestions);
        setError("");
        port
          .listThreads(agentKey)
          .then((listed) => {
            if (!cancelled) setThreads(listed);
          })
          .catch(() => undefined);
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
  }, [agentKey, enabled, port]);

  useEffect(() => {
    if (!enabled) return;
    const refresh = () => {
      if (sendingRef.current || document.visibilityState === "hidden") return;
      const key = agentRef.current;
      port
        .listThreads(key)
        .then((listed) => {
          if (agentRef.current === key) setThreads(listed);
        })
        .catch(() => undefined);
    };
    const timer = window.setInterval(refresh, 30_000);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [enabled, port]);

  async function deliver(text: string, modality: "text" | "voice") {
    const cleaned = text.trim();
    const current = detailRef.current;
    if (!cleaned || !current || sendingRef.current) return;
    sendingRef.current = true;
    setSending(true);
    setLive("");
    if (modality === "text") setDraft("");
    beginSpokenTurn(playbackRef.current);
    // Show the owner's line right away so it always sits above the answer as it streams in.
    const owner: AssistantMessage = {
      id: `local-owner-${current.messages.length + 1}`,
      role: "owner",
      modality,
      body: cleaned,
      model: null,
    };
    setDetail({ ...current, messages: [...current.messages, owner] });
    try {
      const turn = await port.streamMessage(current.thread.id, cleaned, (delta) => setLive((value) => value + delta), modality);
      speakReply(playbackRef.current, turn.reply.body);
      const nextStatus = await port.status();
      setDetail(appendTurn(current, cleaned, turn, modality, owner));
      setOutboundDraft(turn.outboundDraft ?? null);
      setActions(turn.actions ?? []);
      setSuggestions(turn.suggestions.length > 0 ? turn.suggestions : await port.listSuggestions().catch(() => []));
      setStatus(nextStatus);
      setLive("");
      setError("");
      const key = agentRef.current;
      port
        .listThreads(key)
        .then((listed) => {
          if (agentRef.current === key) setThreads(listed);
        })
        .catch(() => undefined);
    } catch (reason) {
      setDetail(current);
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

  async function sendText(text: string) {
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
    setActions([]);
    setOutboundDraft(null);
    setDraft("");
    setError("");
  }

  async function openThread(id: string) {
    if (detailRef.current?.thread.id === id) return;
    const key = agentRef.current;
    const next = await port.getThread(id);
    if (agentRef.current !== key) return;
    setDetail(next);
    setActions([]);
    setOutboundDraft(null);
    setDraft("");
    setError("");
  }

  async function renameThread(id: string, title: string) {
    const saved = await port.renameThread(id, title);
    setThreads((current) => current.map((item) => (item.id === saved.id ? saved : item)));
    setDetail((current) => (current && current.thread.id === saved.id ? { ...current, thread: saved } : current));
  }

  async function deleteThread(id: string) {
    const key = agentRef.current;
    await port.deleteThread(id);
    const listed = await port.listThreads(key);
    if (agentRef.current !== key) return;
    if (detailRef.current?.thread.id !== id) {
      setThreads(listed);
      return;
    }
    if (listed.length === 0) {
      const created = await port.createThread("text", key);
      setThreads([created]);
      setDetail({ thread: created, messages: [] });
    } else {
      setThreads(listed);
      setDetail(await port.getThread(listed[0].id));
    }
    setActions([]);
    setOutboundDraft(null);
    setDraft("");
  }

  function replaceAction(saved: ProposedAction) {
    setActions((current) => current.map((item) => (item.id === saved.id ? saved : item)));
  }

  async function runAction(id: string, run: (actionId: string) => Promise<ProposedAction>) {
    setActing(true);
    try {
      replaceAction(await run(id));
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "That action did not go through.");
    } finally {
      setActing(false);
    }
  }

  const confirmAction = (id: string) => runAction(id, (actionId) => port.confirmAction(actionId));
  const cancelAction = (id: string) => runAction(id, (actionId) => port.cancelAction(actionId));

  async function confirmAll() {
    setActing(true);
    try {
      for (const item of actionsRef.current.filter((row) => row.status === "proposed")) {
        replaceAction(await port.confirmAction(item.id));
      }
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "That action did not go through.");
    } finally {
      setActing(false);
    }
  }

  return {
    actions,
    acting,
    confirmAction,
    cancelAction,
    confirmAll,
    detail,
    status,
    suggestions,
    error,
    loading,
    sending,
    live,
    draft,
    setDraft,
    send,
    sendText,
    sendVoice,
    outboundDraft,
    threads,
    startNew,
    openThread,
    renameThread,
    deleteThread,
  };
}
