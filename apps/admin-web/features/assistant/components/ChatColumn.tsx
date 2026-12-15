"use client";

import { AgentOrb } from "@/components/agent-orb/AgentOrb";
import { type OrbAgent, orbStateFrom } from "@/components/agent-orb/orb";
import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Trash2 } from "lucide-react";
import type { ListenPhase } from "../listen/opening";
import type { AssistantStatus, Suggestion, ThreadDetail } from "../types";
import { Composer } from "./Composer";
import { ListenButton } from "./ListenButton";
import { MessageList } from "./MessageList";
import { ModeBadge } from "./ModeBadge";
import { NextStepsStrip } from "./NextStepsStrip";
import { SpeakerToggle } from "./SpeakerToggle";
import { SuggestionChips } from "./SuggestionChips";
import { VoicePhaser } from "./VoicePhaser";

export function ChatColumn({
  detail,
  status,
  suggestions,
  error,
  loading,
  sending,
  draft,
  onDraft,
  onSend,
  onChoose,
  onDeleteChat,
  showSteps,
  heading,
  title,
  askLabel,
  orbAgent,
  speaker,
  listen,
}: {
  detail: ThreadDetail | null;
  status: AssistantStatus | null;
  suggestions: Suggestion[];
  error: string;
  loading: boolean;
  sending: boolean;
  draft: string;
  onDraft: (value: string) => void;
  onSend: () => void;
  onChoose?: (text: string) => void;
  onDeleteChat?: () => void;
  showSteps: boolean;
  heading: boolean;
  title?: string;
  askLabel?: string;
  orbAgent?: OrbAgent | null;
  speaker?: { enabled: boolean; onToggle: () => void };
  listen?: {
    phase: ListenPhase;
    speaking: boolean;
    notice: string;
    reducedMotion: boolean;
    onToggle: () => void;
    readBars: () => number[];
    readLevel: () => number;
  };
}) {
  if (loading) return <Skeleton className="h-64" />;
  if (error && !detail) return <ErrorState what="The Personal Assistant Agent" onRetry={() => window.location.reload()} />;
  const lastAssistant = [...(detail?.messages ?? [])].reverse().find((message) => message.role === "assistant");
  const orbState = listen ? orbStateFrom(listen.phase === "listening", listen.speaking) : "idle";
  return (
    <div className="flex min-h-[420px] flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3">
          {orbAgent ? <AgentOrb agent={orbAgent} state={orbState} size={40} /> : null}
          <div className="min-w-0">
            {heading ? <h1 className="display text-2xl leading-tight">{title ?? "Personal Assistant Agent"}</h1> : null}
            {status?.mode === "mock" ? (
              <p className="mt-1 text-xs text-muted">Mock mode uses fleet counts on this desk. No model is called.</p>
            ) : null}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {listen && (listen.speaking || listen.phase === "listening") ? (
            <VoicePhaser
              mode={listen.speaking ? "speaking" : "listening"}
              readBars={listen.readBars}
              readLevel={listen.readLevel}
              reducedMotion={listen.reducedMotion}
            />
          ) : null}
          {listen ? <ListenButton phase={listen.phase} onToggle={listen.onToggle} agent={orbAgent ?? undefined} /> : null}
          {speaker ? <SpeakerToggle enabled={speaker.enabled} onToggle={speaker.onToggle} /> : null}
          {onDeleteChat ? (
            <Button
              type="button"
              variant="outline"
              size="icon"
              aria-label="Delete this chat"
              title="Delete this chat"
              onClick={onDeleteChat}
            >
              <Trash2 className="h-4 w-4" />
            </Button>
          ) : null}
          <ModeBadge status={status} />
        </div>
      </div>
      {listen?.notice ? (
        <p aria-live="polite" className="text-xs text-muted">
          {listen.notice}
        </p>
      ) : null}
      {error ? <p className="text-xs text-muted">{error}</p> : null}
      <div className="flex-1 space-y-4">
        <MessageList messages={detail?.messages ?? []} />
        {onChoose ? <SuggestionChips suggestions={suggestions} disabled={sending} onChoose={onChoose} /> : null}
        {showSteps && lastAssistant ? <NextStepsStrip suggestions={suggestions} /> : null}
      </div>
      <Composer
        draft={draft}
        sending={sending}
        onDraft={onDraft}
        onSend={onSend}
        label={askLabel ?? `Message ${title ?? "the Personal Assistant Agent"}`}
        placeholder={title ? `Message ${title}` : undefined}
        fieldId="agent-chat-draft"
      />
    </div>
  );
}
