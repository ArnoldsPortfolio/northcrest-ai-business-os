"use client";

import { orbForAgentKey } from "@/components/agent-orb/orb";
import { ChatColumn } from "@/features/assistant/components/ChatColumn";
import { ListenButton } from "@/features/assistant/components/ListenButton";
import { ListenGesturePrompt } from "@/features/assistant/components/ListenGesturePrompt";
import { VoicePhaser } from "@/features/assistant/components/VoicePhaser";
import { useReplySpeaker } from "@/features/assistant/hooks/use-reply-speaker";
import { ListenSession } from "@/features/assistant/listen/listen-session";
import { AnalyserMicMeter } from "@/features/assistant/listen/mic-meter";
import type { ListenPhase } from "@/features/assistant/listen/opening";
import { BrowserSpeechInput } from "@/features/assistant/listen/speech-input";
import type { AgentCatalogResponse, AgentProfile } from "@/features/assistant/types";
import { chatHref } from "@/features/agents-hub/chips";
import { usePorts } from "@/lib/ports";
import { cn } from "@/lib/utils";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { AgentProfileSheet } from "./AgentProfileSheet";
import { AgentTree } from "./AgentTree";
import { ChatHistory } from "./ChatHistory";
import { ConfirmDialog } from "./ConfirmDialog";
import { historyTitle } from "./history";
import { agentRows, findAgent, parentKey, toggleFolder } from "./tree";
import { useAgentChat } from "./use-agent-chat";

export function AgentsDesk({ agentKey }: { agentKey: string }) {
  const { assistant, voice } = usePorts();
  const router = useRouter();
  const speaker = useReplySpeaker(voice);
  const chat = useAgentChat(assistant, agentKey, speaker.playback);
  const [catalog, setCatalog] = useState<AgentCatalogResponse | null>(null);
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [phase, setPhase] = useState<ListenPhase>("off");
  const [notice, setNotice] = useState("");
  const [profile, setProfile] = useState<AgentProfile | null>(null);
  const [reducedMotion, setReducedMotion] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const sendVoiceRef = useRef(chat.sendVoice);
  sendVoiceRef.current = chat.sendVoice;
  const listenRef = useRef<ListenSession | null>(null);
  if (listenRef.current === null) {
    listenRef.current = new ListenSession(new AnalyserMicMeter(), new BrowserSpeechInput(), (text) => {
      void sendVoiceRef.current(text);
    });
  }

  useEffect(() => {
    let cancelled = false;
    assistant
      .agents()
      .then((next) => {
        if (!cancelled) setCatalog(next);
      })
      .catch(() => {
        if (!cancelled) setCatalog(null);
      });
    return () => {
      cancelled = true;
    };
  }, [assistant]);

  useEffect(() => {
    if (!catalog) return;
    const parent = parentKey(catalog, agentKey);
    if (!parent) return;
    setExpanded((current) => {
      if (current.has(parent)) return current;
      return toggleFolder(current, parent);
    });
  }, [agentKey, catalog]);

  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const apply = () => setReducedMotion(media.matches);
    apply();
    media.addEventListener("change", apply);
    return () => media.removeEventListener("change", apply);
  }, []);

  useEffect(() => {
    if (!agentKey) return;
    listenRef.current?.stop();
    setPhase("off");
    setNotice("");
  }, [agentKey]);

  useEffect(() => {
    const session = listenRef.current;
    if (!session) return;
    if (speaker.speaking) {
      session.pauseRecognition();
      return;
    }
    if (phase === "listening") session.resumeRecognition();
  }, [phase, speaker.speaking]);

  const applyPhase = useCallback((next: ListenPhase) => {
    setPhase(next);
    if (next === "unsupported") {
      setNotice("Voice input is not available in this browser. You can still type.");
      return;
    }
    if (next === "no-device") {
      setNotice("No microphone was found. You can still type.");
      return;
    }
    setNotice("");
  }, []);

  const rows = catalog ? agentRows(catalog, expanded) : [];
  const selected = catalog ? findAgent(catalog, agentKey) : null;
  const canChat = !selected || selected.enabled;
  const title = selected?.name ?? "Personal Assistant Agent";
  const orbAgent = orbForAgentKey(agentKey);

  async function toggleListen() {
    if (!canChat) return;
    const next = await listenRef.current?.toggle();
    if (next) applyPhase(next);
  }

  async function openProfile(key: string) {
    setProfile(await assistant.profile(key));
  }

  const readBars = useCallback(() => listenRef.current?.bars() ?? [0, 0, 0, 0, 0], []);
  const readLevel = useCallback(() => speaker.playbackLevel.current, [speaker.playbackLevel]);

  return (
    <div
      className={cn(
        "grid gap-4",
        canChat ? "md:grid-cols-2 lg:grid-cols-[220px_220px_minmax(0,1fr)]" : "md:grid-cols-[220px_minmax(0,1fr)]",
      )}
    >
      <AgentTree
        rows={rows}
        agentKey={agentKey}
        expanded={expanded}
        onSelect={(key) => router.replace(chatHref(key))}
        onToggle={(key) => setExpanded((current) => toggleFolder(current, key))}
      />
      {canChat ? (
        <ChatHistory
          threads={chat.threads}
          activeId={chat.detail?.thread.id ?? null}
          busy={chat.sending}
          onNew={() => void chat.startNew()}
          onOpen={(id) => void chat.openThread(id)}
          onRename={(id, next) => chat.renameThread(id, next)}
          onDelete={(id) => chat.deleteThread(id)}
        />
      ) : null}
      <div className={canChat ? "min-w-0 md:col-span-2 lg:col-span-1" : "min-w-0"}>
        {selected ? (
          <button type="button" className="mb-2 text-sm underline" onClick={() => void openProfile(selected.key)}>
            {selected.name} profile
          </button>
        ) : null}
        {canChat ? (
          <ChatColumn
            detail={chat.detail}
            status={chat.status}
            suggestions={chat.suggestions}
            error={chat.error}
            loading={chat.loading}
            sending={chat.sending}
            draft={chat.draft}
            onDraft={chat.setDraft}
            onSend={() => void chat.send()}
            onChoose={(text) => void chat.sendChoice(text)}
            onDeleteChat={chat.detail ? () => setConfirmDelete(true) : undefined}
            showSteps={agentKey === "personal-assistant"}
            heading
            title={title}
            askLabel={`Message ${title}`}
            orbAgent={orbAgent}
            speaker={{ enabled: speaker.enabled, onToggle: speaker.toggle }}
            listen={{
              phase,
              speaking: speaker.speaking,
              notice,
              reducedMotion,
              onToggle: () => void toggleListen(),
              readBars,
              readLevel,
            }}
          />
        ) : (
          <p className="rounded-2xl border border-line p-4 text-sm">Turn this department on in Settings to chat with {selected?.name}.</p>
        )}
        {speaker.speaking || phase === "listening" ? (
          <div className="mt-3 flex items-center gap-3 lg:hidden">
            <VoicePhaser
              mode={speaker.speaking ? "speaking" : "listening"}
              readBars={readBars}
              readLevel={readLevel}
              reducedMotion={reducedMotion}
            />
            <ListenButton phase={phase} onToggle={() => void toggleListen()} agent={orbAgent ?? undefined} />
          </div>
        ) : null}
      </div>
      {phase === "needs-gesture" ? (
        <ListenGesturePrompt onAllow={() => void listenRef.current?.start().then((next) => applyPhase(next))} />
      ) : null}
      <AgentProfileSheet profile={profile} onClose={() => setProfile(null)} />
      <ConfirmDialog
        open={confirmDelete}
        title="Delete this chat?"
        body={`Delete ${historyTitle(chat.detail?.thread.title ?? "")} and its messages. This cannot be undone.`}
        confirmLabel="Delete chat"
        onCancel={() => setConfirmDelete(false)}
        onConfirm={() => {
          const id = chat.detail?.thread.id;
          setConfirmDelete(false);
          if (id) void chat.deleteThread(id);
        }}
      />
    </div>
  );
}
