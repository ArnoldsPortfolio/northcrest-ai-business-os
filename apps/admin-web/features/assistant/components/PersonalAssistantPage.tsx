"use client";

import { DeskChat } from "@/features/assistant-voice/DeskChat";
import { useVoiceHost } from "@/features/assistant-voice/voice-host";
import { cn } from "@/lib/utils";
import { useState } from "react";
import { useAssistantRuntime } from "../runtime";
import { NextStepsStrip } from "./NextStepsStrip";

export function PersonalAssistantPage() {
  const runtime = useAssistantRuntime();
  const voice = useVoiceHost();
  const [pane, setPane] = useState<"chat" | "next">("chat");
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
    <div>
      <div className="mb-4 flex gap-1 lg:hidden">
        <PaneButton active={pane === "chat"} onClick={() => setPane("chat")}>
          Chat
        </PaneButton>
        <PaneButton active={pane === "next"} onClick={() => setPane("next")}>
          Next steps
        </PaneButton>
      </div>
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className={pane === "chat" ? "block" : "hidden lg:block"}>
          <DeskChat onMic={voice.openVoice} />
        </div>
        <aside className={cn("raised h-fit rounded-2xl p-4", pane === "next" ? "block" : "hidden lg:block")}>
          <NextStepsStrip suggestions={thread.suggestions} />
        </aside>
      </div>
    </div>
  );
}

function PaneButton({ active, onClick, children }: { active: boolean; onClick: () => void; children: string }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn("rounded-xl px-3 py-1.5 text-xs font-medium", active ? "bg-ink text-paper" : "text-muted")}
    >
      {children}
    </button>
  );
}
