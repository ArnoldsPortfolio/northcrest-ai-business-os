"use client";

import { useEffect, useRef, useState } from "react";
import { beginSpokenTurn, speakReply } from "../chat-voice";
import type { AssistantPort } from "../ports";
import type { AssistantStatus, Suggestion, ThreadDetail, TurnResult } from "../types";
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
  const detailRef = useRef(detail);
  detailRef.current = detail;
  const sendingRef = useRef(false);

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;
    setLoading(true);
    loadAssistant(port, agentKey)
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
  }, [agentKey, enabled, port]);

  async function deliver(text: string, modality: "text" | "voice") {
    const cleaned = text.trim();
    const current = detailRef.current;
    if (!cleaned || !current || sendingRef.current) return;
    sendingRef.current = true;
    setSending(true);
    setLive("");
    if (modality === "text") setDraft("");
    beginSpokenTurn(playbackRef.current);
    try {
      const turn = await port.streamMessage(current.thread.id, cleaned, (delta) => setLive((value) => value + delta), modality);
      speakReply(playbackRef.current, turn.reply.body);
      const nextStatus = await port.status();
      setDetail(appendTurn(current, cleaned, turn, modality));
      setOutboundDraft(turn.outboundDraft ?? null);
      setSuggestions(turn.suggestions);
      setStatus(nextStatus);
      setLive("");
      setError("");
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

  async function sendText(text: string) {
    await deliver(text, "text");
  }

  async function sendVoice(text: string) {
    await deliver(text, "voice");
  }

  return { detail, status, suggestions, error, loading, sending, live, draft, setDraft, send, sendText, sendVoice, outboundDraft };
}
