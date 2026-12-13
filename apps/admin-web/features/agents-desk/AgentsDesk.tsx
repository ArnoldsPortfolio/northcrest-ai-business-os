"use client";

import { ChatColumn } from "@/features/assistant/components/ChatColumn";
import { ListenButton } from "@/features/assistant/components/ListenButton";
import { ListenGesturePrompt } from "@/features/assistant/components/ListenGesturePrompt";
import { VoicePhaser } from "@/features/assistant/components/VoicePhaser";
import { useAssistantThread } from "@/features/assistant/hooks/use-assistant-thread";
import { useReplySpeaker } from "@/features/assistant/hooks/use-reply-speaker";
import { ListenSession } from "@/features/assistant/listen/listen-session";
import { AnalyserMicMeter } from "@/features/assistant/listen/mic-meter";
import type { ListenPhase } from "@/features/assistant/listen/opening";
import { BrowserSpeechInput } from "@/features/assistant/listen/speech-input";
import type { AgentProfile } from "@/features/assistant/types";
import { usePorts } from "@/lib/ports";
import { cn } from "@/lib/utils";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { AgentProfileSheet } from "./AgentProfileSheet";
import { type AgentRow, agentRows } from "./tree";

export function AgentsDesk({ agentKey }: { agentKey: string }) {
  const { assistant, voice } = usePorts();
  const router = useRouter();
  const speaker = useReplySpeaker(voice);
  const thread = useAssistantThread(assistant, true, speaker.playback, agentKey);
  const [rows, setRows] = useState<AgentRow[]>([]);
  const [phase, setPhase] = useState<ListenPhase>("off");
  const [notice, setNotice] = useState("");
  const [profile, setProfile] = useState<AgentProfile | null>(null);
  const [reducedMotion, setReducedMotion] = useState(false);
  const sendVoiceRef = useRef(thread.sendVoice);
  sendVoiceRef.current = thread.sendVoice;
  const listenRef = useRef<ListenSession | null>(null);
  if (listenRef.current === null) {
    listenRef.current = new ListenSession(new AnalyserMicMeter(), new BrowserSpeechInput(), (text) => {
      void sendVoiceRef.current(text);
    });
  }

  useEffect(() => {
    assistant
      .agents()
      .then((catalog) => setRows(agentRows(catalog)))
      .catch(() => setRows([]));
  }, [assistant]);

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

  const selected = rows.find((row) => row.key === agentKey);
  const canChat = !selected || selected.enabled;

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
    <div className="grid gap-4 lg:grid-cols-[240px_minmax(0,1fr)]">
      <nav aria-label="Agents" className="flex gap-2 overflow-x-auto lg:flex-col lg:overflow-visible">
        {rows.map((row) => (
          <button
            key={row.key}
            type="button"
            aria-current={row.key === agentKey ? "page" : undefined}
            onClick={() => router.replace(`/agents?agent=${row.key}`)}
            className={cn(
              "shrink-0 rounded-xl border border-line px-3 py-2 text-left text-sm",
              row.depth === 1 ? "lg:ml-3" : "",
              row.key === agentKey ? "bg-ink text-paper" : "bg-paper text-ink",
              row.enabled ? "" : "opacity-60",
            )}
          >
            <span className="block font-medium">{row.name}</span>
            <span className="block text-[11px] opacity-80">{row.enabled ? "Shown" : "Off in Settings"}</span>
          </button>
        ))}
      </nav>
      <div>
        {selected ? (
          <button type="button" className="mb-2 text-sm underline" onClick={() => void openProfile(selected.key)}>
            {selected.name} profile
          </button>
        ) : null}
        {canChat ? (
          <ChatColumn
            detail={thread.detail}
            status={thread.status}
            suggestions={thread.suggestions}
            error={thread.error}
            loading={thread.loading}
            sending={thread.sending}
            draft={thread.draft}
            onDraft={thread.setDraft}
            onSend={() => void thread.send()}
            showSteps={agentKey === "personal-assistant"}
            heading
            title={selected?.name ?? "Personal Assistant Agent"}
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
            <ListenButton phase={phase} onToggle={() => void toggleListen()} />
          </div>
        ) : null}
      </div>
      {phase === "needs-gesture" ? (
        <ListenGesturePrompt onAllow={() => void listenRef.current?.start().then((next) => applyPhase(next))} />
      ) : null}
      <AgentProfileSheet profile={profile} onClose={() => setProfile(null)} />
    </div>
  );
}
