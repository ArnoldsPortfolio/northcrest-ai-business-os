"use client";

import { DeskChat } from "@/features/assistant-voice/DeskChat";
import { useVoiceHost } from "@/features/assistant-voice/voice-host";
import { useAssistantRuntime } from "../runtime";
import { NextStepsStrip } from "./NextStepsStrip";

export function PersonalAssistantPage() {
  const runtime = useAssistantRuntime();
  const voice = useVoiceHost();
  if (!runtime.allowed) {
    return (
      <div className="rounded-2xl border border-line p-6">
        <h1 className="display text-3xl">Personal Assistant Agent</h1>
        <p className="mt-2 text-sm text-muted">The Personal Assistant Agent is not available for this role.</p>
      </div>
    );
  }
  const { thread } = runtime;
  return (
    <div className="grid min-w-0 gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(16rem,20rem)]">
      <DeskChat onMic={voice.openVoice} />
      <aside className="raised h-fit rounded-2xl p-4">
        <NextStepsStrip suggestions={thread.suggestions} />
      </aside>
    </div>
  );
}
