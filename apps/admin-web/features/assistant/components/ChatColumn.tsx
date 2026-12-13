"use client";

import { ErrorState } from "@/components/states";
import { Skeleton } from "@/components/ui/skeleton";
import type { AssistantStatus, Suggestion, ThreadDetail } from "../types";
import { Composer } from "./Composer";
import { MessageList } from "./MessageList";
import { ModeBadge } from "./ModeBadge";
import { NextStepsStrip } from "./NextStepsStrip";
import { SpeakerToggle } from "./SpeakerToggle";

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
  showSteps,
  heading,
  speaker,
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
  showSteps: boolean;
  heading: boolean;
  speaker?: { enabled: boolean; onToggle: () => void };
}) {
  if (loading) return <Skeleton className="h-64" />;
  if (error && !detail) return <ErrorState what="The Personal Assistant Agent" onRetry={() => window.location.reload()} />;
  const lastAssistant = [...(detail?.messages ?? [])].reverse().find((message) => message.role === "assistant");
  return (
    <div className="flex min-h-[420px] flex-col gap-4">
      <div className="flex items-center justify-between gap-3">
        <div>
          {heading ? <h1 className="display text-2xl">Personal Assistant Agent</h1> : null}
          {status?.mode === "mock" ? (
            <p className="mt-1 text-xs text-muted">Mock mode uses fleet counts on this desk. No model is called.</p>
          ) : null}
        </div>
        <div className="flex items-center gap-2">
          {speaker ? <SpeakerToggle enabled={speaker.enabled} onToggle={speaker.onToggle} /> : null}
          <ModeBadge status={status} />
        </div>
      </div>
      {error ? <p className="text-xs text-muted">{error}</p> : null}
      <div className="flex-1 space-y-4">
        <MessageList messages={detail?.messages ?? []} />
        {showSteps && lastAssistant ? <NextStepsStrip suggestions={suggestions} /> : null}
      </div>
      <Composer draft={draft} sending={sending} onDraft={onDraft} onSend={onSend} />
    </div>
  );
}
