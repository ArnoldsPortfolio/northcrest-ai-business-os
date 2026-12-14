"use client";

import { listenControls, useAssistantRuntime } from "../runtime";
import { ChatColumn } from "./ChatColumn";
import { NextStepsStrip } from "./NextStepsStrip";

export function PersonalAssistantPage() {
  const runtime = useAssistantRuntime();
  if (!runtime.allowed) {
    return (
      <div className="rounded-2xl border border-line p-6">
        <h1 className="display text-3xl">Personal Assistant Agent</h1>
        <p className="mt-2 text-sm text-muted">The Personal Assistant Agent is not available for this role.</p>
      </div>
    );
  }
  const { thread, speaker } = runtime;
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(16rem,20rem)]">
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
        showSteps={false}
        heading
        speaker={{ enabled: speaker.enabled, onToggle: speaker.toggle }}
        listen={listenControls(runtime)}
      />
      <aside className="raised h-fit rounded-2xl p-4">
        <NextStepsStrip suggestions={thread.suggestions} />
      </aside>
    </div>
  );
}
