"use client";

import { useEffect, useRef, useState } from "react";
import { beginSpokenTurn, speakReply } from "../chat-voice";
import type { ActivityStep } from "../chat/activity";
import { type PendingFile, defaultText, kindOf, refusal } from "../chat/attachments";
import { type QueuedMessage, dequeue, enqueue, takeNext } from "../chat/message-queue";
import type { AssistantPort } from "../ports";
import type {
  AssistantMessage,
  AssistantStatus,
  ChatFile,
  ProposedAction,
  Suggestion,
  ThreadDetail,
  ThreadSummary,
  TurnResult,
} from "../types";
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
  const abortRef = useRef<AbortController | null>(null);
  const liveRef = useRef("");
  const lastRef = useRef<{ text: string; modality: "text" | "voice"; files: ChatFile[] } | null>(null);
  const [files, setFiles] = useState<PendingFile[]>([]);
  const filesRef = useRef<PendingFile[]>([]);
  filesRef.current = files;
  const fileSeq = useRef(0);
  const [queue, setQueue] = useState<QueuedMessage[]>([]);
  const [paused, setPaused] = useState(false);
  const queueSeq = useRef(0);
  const [tools, setTools] = useState<ActivityStep[]>([]);
  const [toolsFor, setToolsFor] = useState<Record<string, ActivityStep[]>>({});
  const toolsRef = useRef<ActivityStep[]>([]);
  const [marks, setMarks] = useState<Record<string, "stopped" | "interrupted">>({});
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

  /** Picked files upload right away and wait beside the message box until it is sent. */
  async function addFiles(picked: File[]) {
    for (const file of picked) {
      const reason = refusal(file, filesRef.current.length);
      fileSeq.current += 1;
      const key = `pick-${fileSeq.current}`;
      const entry: PendingFile = {
        key,
        name: file.name,
        size: file.size,
        kind: kindOf(file),
        status: reason ? "failed" : "uploading",
        error: reason || undefined,
      };
      filesRef.current = [...filesRef.current, entry];
      setFiles(filesRef.current);
      if (reason) continue;
      try {
        const saved = await port.uploadAttachment(file);
        patchFile(key, { status: "ready", file: saved, kind: saved.kind });
      } catch (failure) {
        patchFile(key, { status: "failed", error: uploadFailure(failure) });
      }
    }
  }

  function patchFile(key: string, change: Partial<PendingFile>) {
    filesRef.current = filesRef.current.map((item) => (item.key === key ? { ...item, ...change } : item));
    setFiles(filesRef.current);
  }

  function removeFile(key: string) {
    filesRef.current = filesRef.current.filter((item) => item.key !== key);
    setFiles(filesRef.current);
  }

  async function deliver(
    text: string,
    modality: "text" | "voice",
    reuseOwner = false,
    edit?: { id: string; original: ThreadDetail },
    withFiles: boolean | ChatFile[] = false,
  ) {
    const pending = withFiles === true ? filesRef.current.filter((item) => item.status === "ready" && item.file) : [];
    const attached = Array.isArray(withFiles) ? withFiles : pending.map((item) => item.file as ChatFile);
    const cleaned = text.trim() || defaultText(attached.map((item) => item.name));
    const current = detailRef.current;
    if (!cleaned || !current || sendingRef.current) return;
    if (withFiles === true && filesRef.current.some((item) => item.status === "uploading")) return;
    if (withFiles === true) {
      filesRef.current = filesRef.current.filter((item) => item.status === "failed");
      setFiles(filesRef.current);
    }
    sendingRef.current = true;
    setSending(true);
    setLive("");
    liveRef.current = "";
    toolsRef.current = [];
    setTools([]);
    lastRef.current = { text: cleaned, modality, files: attached };
    const controller = new AbortController();
    abortRef.current = controller;
    setError("");
    if (modality === "text") setDraft("");
    beginSpokenTurn(playbackRef.current);
    // Show the owner's line right away so it always sits above the answer as it streams in.
    const owner: AssistantMessage = {
      id: `local-owner-${current.messages.length + 1}`,
      role: "owner",
      modality,
      body: cleaned,
      model: null,
      ...(attached.length > 0 ? { attachments: attached } : {}),
    };
    const lastLine = current.messages[current.messages.length - 1];
    const keepOwner = reuseOwner && lastLine?.role === "owner" && lastLine.body === cleaned;
    const shown = keepOwner ? current : { ...current, messages: [...current.messages, owner] };
    setDetail(shown);
    try {
      const turn = await port.streamMessage(
        current.thread.id,
        cleaned,
        (delta) => {
          liveRef.current += delta;
          setLive((value) => value + delta);
        },
        modality,
        controller.signal,
        {
          editMessageId: edit?.id,
          attachmentIds: attached.map((item) => item.id),
          onActivity: (step) => {
            const known = toolsRef.current.some((item) => item.id === step.id);
            toolsRef.current = known
              ? toolsRef.current.map((item) => (item.id === step.id ? { ...item, ...step } : item))
              : [...toolsRef.current, step];
            setTools(toolsRef.current);
          },
        },
      );
      const ran =
        toolsRef.current.length > 0
          ? toolsRef.current.map((item) => ({ ...item, state: item.state === "active" ? ("done" as const) : item.state }))
          : [{ id: "reason", label: "Working through the request", state: "done" as const }];
      setToolsFor((known) => ({ ...known, [turn.reply.id]: ran }));
      speakReply(playbackRef.current, turn.reply.body);
      const nextStatus = await port.status();
      setDetail(
        appendTurn(
          keepOwner ? { ...current, messages: current.messages.slice(0, -1) } : current,
          cleaned,
          turn,
          modality,
          keepOwner ? lastLine : owner,
        ),
      );
      setOutboundDraft(turn.outboundDraft ?? null);
      setActions(turn.actions ?? []);
      setSuggestions(turn.suggestions.length > 0 ? turn.suggestions : await port.listSuggestions().catch(() => []));
      setStatus(nextStatus);
      setLive("");
      setError("");
      setPaused(false);
      const key = agentRef.current;
      port
        .listThreads(key)
        .then((listed) => {
          if (agentRef.current === key) setThreads(listed);
        })
        .catch(() => undefined);
    } catch (reason) {
      const stopped = controller.signal.aborted || (reason instanceof Error && reason.name === "AbortError");
      const partial = liveRef.current.trim();
      if (partial) {
        // Keep what already arrived, and say plainly that it is unfinished.
        const kept: AssistantMessage = {
          id: `local-partial-${Date.now()}`,
          role: "assistant",
          modality: "text",
          body: partial,
          model: null,
        };
        setDetail({ ...shown, messages: [...shown.messages, kept] });
        setMarks((current) => ({ ...current, [kept.id]: stopped ? "stopped" : "interrupted" }));
      } else if (!keepOwner) {
        setDetail(edit?.original ?? current);
        if (modality === "text") setDraft(attached.length > 0 && !text.trim() ? "" : cleaned);
        if (pending.length > 0) {
          filesRef.current = [...pending, ...filesRef.current];
          setFiles(filesRef.current);
        }
      }
      if (!stopped) setError(reason instanceof Error ? reason.message : "The message was not sent.");
      setLive("");
      // A stop or a failure holds the queue, so the owner decides what goes out next.
      setPaused(true);
    } finally {
      abortRef.current = null;
      sendingRef.current = false;
      setSending(false);
    }
  }

  /** Stops the reply that is being written. Whatever already arrived stays on screen. */
  function stop() {
    abortRef.current?.abort();
  }

  /** Tries the last message again after a stop or an interruption. */
  async function retry() {
    const last = lastRef.current;
    const base = detailRef.current;
    if (!last || !base || sendingRef.current) return;
    const tail = base.messages[base.messages.length - 1];
    const trimmed = tail && marks[tail.id] ? { ...base, messages: base.messages.slice(0, -1) } : base;
    detailRef.current = trimmed;
    setDetail(trimmed);
    setError("");
    await deliver(last.text, last.modality, true, undefined, last.files);
  }

  /** Asks the same question again as a new turn. */
  async function askAgain() {
    const base = detailRef.current;
    const lastOwner = [...(base?.messages ?? [])].reverse().find((message) => message.role === "owner");
    if (lastOwner) await deliver(lastOwner.body, "text");
  }

  /** Replaces one sent line, and everything after it, with a fresh answer. */
  async function editMessage(messageId: string, text: string) {
    const base = detailRef.current;
    if (!base || sendingRef.current) return;
    const at = base.messages.findIndex((message) => message.id === messageId);
    if (at < 0) return;
    const trimmed = { ...base, messages: base.messages.slice(0, at) };
    detailRef.current = trimmed;
    setDetail(trimmed);
    setActions([]);
    setOutboundDraft(null);
    await deliver(text, "text", false, { id: messageId, original: base });
  }

  /** While the agent is answering, a typed message waits in line instead of being lost. */
  function hold(text: string) {
    queueSeq.current += 1;
    setQueue((current) => enqueue(current, text, `queued-${queueSeq.current}`));
    setDraft("");
  }

  async function send() {
    if (sendingRef.current) {
      // Files cannot wait in line. They stay beside the box until the reply is done.
      if (filesRef.current.length === 0) hold(draft);
      return;
    }
    await deliver(draft, "text", false, undefined, true);
  }

  async function sendText(text: string) {
    if (sendingRef.current) {
      hold(text);
      return;
    }
    await deliver(text, "text", false, undefined, true);
  }

  const unqueue = (id: string) => setQueue((current) => dequeue(current, id));
  const resumeQueue = () => setPaused(false);

  const deliverRef = useRef(deliver);
  deliverRef.current = deliver;
  // biome-ignore lint/correctness/useExhaustiveDependencies: deliver is read through a ref so this runs only when the line changes
  useEffect(() => {
    const step = takeNext(queue, sending, paused);
    if (!step) return;
    setQueue(step.rest);
    void deliverRef.current(step.next.text, "text");
  }, [queue, sending, paused]);

  async function sendVoice(text: string) {
    // A second thing said while the first is still being answered waits in line. It used to be dropped.
    if (sendingRef.current) {
      queueSeq.current += 1;
      setQueue((current) => enqueue(current, text, `queued-${queueSeq.current}`));
      return;
    }
    await deliver(text, "voice");
  }

  async function startNew() {
    const key = agentRef.current;
    const created = await port.createThread("text", key);
    const listed = await port.listThreads(key);
    if (agentRef.current !== key) return;
    setThreads(listed.some((item) => item.id === created.id) ? listed : [created, ...listed]);
    setDetail({ thread: created, messages: [] });
    setQueue([]);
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
    setQueue([]);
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
    files,
    addFiles,
    removeFile,
    send,
    sendText,
    sendVoice,
    stop,
    retry,
    askAgain,
    queue,
    queuePaused: paused,
    unqueue,
    resumeQueue,
    editMessage,
    tools,
    toolsFor,
    marks,
    outboundDraft,
    threads,
    startNew,
    openThread,
    renameThread,
    deleteThread,
  };
}

function uploadFailure(reason: unknown): string {
  const raw = reason instanceof Error ? reason.message : "";
  try {
    const detail = JSON.parse(raw)?.detail;
    if (typeof detail === "string" && detail) return detail;
  } catch {
    // not JSON: fall through
  }
  return raw && raw.length < 140 ? raw : "That file could not be added. Try again.";
}
