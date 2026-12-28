"use client";

import { AgentOrb } from "@/components/agent-orb/AgentOrb";
import { orbStateFrom } from "@/components/agent-orb/orb";
import { canUseAssistant } from "@/features/assistant/access";
import { useAssistantRuntime } from "@/features/assistant/runtime";
import { useSession } from "@/features/shell/session-context";
import { cn } from "@/lib/utils";
import { Mic, PhoneOff } from "lucide-react";
import { useState } from "react";
import { type DeskSuggestion, SAMPLE_FIXES, SAMPLE_SUGGESTIONS, type ScheduleFix, decideFix, decideSuggestion } from "./proposals";
import { VOICE_UNAVAILABLE, requestVoiceSession } from "./voice-call";
import { type TranscriptLine, type VoicePhase, hangUp } from "./voice-session";

const PHASE_LABEL: Record<VoicePhase, string> = {
  idle: "Ready",
  listening: "Listening",
  thinking: "Thinking",
  speaking: "Speaking",
  ended: "Ended",
  capped: "Paused",
};

export function TalkToAssistantButton({ onTalk, compact = false }: { onTalk: () => void; compact?: boolean }) {
  const { session } = useSession();
  if (!canUseAssistant(session.role)) return null;
  return (
    <button
      type="button"
      onClick={onTalk}
      aria-label="Talk to my assistant"
      className={cn(
        "flex items-center justify-center gap-2 rounded-xl bg-accent-strong text-white",
        compact ? "w-full px-2 py-2 text-[11px]" : "mx-2 mb-2 px-3 py-2 text-sm",
      )}
    >
      <Mic className="h-4 w-4 shrink-0" aria-hidden />
      Talk to my assistant
    </button>
  );
}

export function VoiceChatPanel({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { session } = useSession();
  const { thread } = useAssistantRuntime();
  const [phase, setPhase] = useState<VoicePhase>("idle");
  const [notice, setNotice] = useState("");
  const [lines, setLines] = useState<TranscriptLine[]>([]);
  const [suggestions, setSuggestions] = useState<DeskSuggestion[]>(SAMPLE_SUGGESTIONS);
  const [fixes, setFixes] = useState<ScheduleFix[]>(SAMPLE_FIXES);
  if (!open || !canUseAssistant(session.role)) return null;

  async function talk() {
    setNotice("");
    setPhase("listening");
    const threadId = thread.detail?.thread.id ?? "";
    const result = await requestVoiceSession(threadId);
    if (!result.available) {
      setNotice(result.message || VOICE_UNAVAILABLE);
      setPhase(result.capped ? "capped" : "idle");
      return;
    }
    setLines(result.transcript);
    setPhase("speaking");
  }

  return (
    <section
      aria-label="Assistant voice chat"
      className="glass-tile fixed bottom-24 right-3 z-50 w-[min(24rem,calc(100%-1.5rem))] rounded-3xl p-3 text-ink md:bottom-6"
    >
      <div className="flex items-center gap-2">
        <AgentOrb agent="assistant" state={orbStateFrom(phase === "listening", phase === "speaking")} size={40} />
        <p className="text-xs uppercase tracking-[0.16em] text-white/60">{PHASE_LABEL[phase]}</p>
      </div>
      {notice ? <p className="mt-2 text-sm">{notice}</p> : null}
      <div className="mt-2 flex gap-2">
        <button type="button" onClick={() => void talk()} className="rounded-xl bg-ink px-3 py-2 text-sm">
          {phase === "listening" ? (
            <AgentOrb agent="assistant" state="listening" size={24} decorative />
          ) : (
            <Mic className="mr-1 inline h-4 w-4" aria-hidden />
          )}
          Talk to my assistant
        </button>
        <button
          type="button"
          aria-label="Hang up"
          onClick={() => {
            setPhase(hangUp(phase));
            onClose();
          }}
          className="rounded-xl border border-white/20 px-3 py-2 text-sm"
        >
          <PhoneOff className="h-4 w-4" aria-hidden />
        </button>
      </div>
      <ol className="mt-3 max-h-32 space-y-1 overflow-auto text-sm">
        {lines.map((line, index) => (
          <li key={`${line.role}-${index}`}>
            {line.role === "owner" ? "You" : "Assistant"}: {line.text}
          </li>
        ))}
      </ol>
      <ProposalList
        title="Suggestions"
        rows={suggestions.filter((item) => item.status === "open").map((item) => ({ id: item.id, label: item.title }))}
        onApply={(id) => setSuggestions((current) => decideSuggestion(current, id, "applied"))}
        onDismiss={(id) => setSuggestions((current) => decideSuggestion(current, id, "dismissed"))}
      />
      <ProposalList
        title="Schedule fixes"
        rows={fixes.filter((item) => item.status === "open").map((item) => ({ id: item.id, label: item.plan }))}
        onApply={(id) => setFixes((current) => decideFix(current, id, "applied"))}
        onDismiss={(id) => setFixes((current) => decideFix(current, id, "dismissed"))}
      />
      {phase === "capped" && !notice ? <p>You've reached this tier's voice minutes. Voice chat is paused until the next period.</p> : null}
    </section>
  );
}

function ProposalList({
  title,
  rows,
  onApply,
  onDismiss,
}: {
  title: string;
  rows: { id: string; label: string }[];
  onApply: (id: string) => void;
  onDismiss: (id: string) => void;
}) {
  if (rows.length === 0) return null;
  return (
    <div className="mt-3 space-y-2">
      <p className="text-xs uppercase tracking-[0.16em] text-white/60">{title}</p>
      {rows.map((row) => (
        <div key={row.id} className="rounded-xl border border-white/10 p-2 text-sm">
          <p>{row.label}</p>
          <div className="mt-2 flex gap-2">
            <button type="button" onClick={() => onApply(row.id)} className="rounded-lg bg-white/10 px-2 py-1">
              Apply
            </button>
            <button type="button" onClick={() => onDismiss(row.id)} className="rounded-lg px-2 py-1 text-white/70">
              Dismiss
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}
