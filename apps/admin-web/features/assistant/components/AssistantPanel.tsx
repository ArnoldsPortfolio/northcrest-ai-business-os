"use client";

import { Sheet, SheetContent } from "@/components/ui/sheet";
import Link from "next/link";
import { useEffect } from "react";
import { listenControls, useAssistantRuntime } from "../runtime";
import { ChatColumn } from "./ChatColumn";

export function AssistantPanel({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const runtime = useAssistantRuntime();
  const stop = runtime.speaker.stop;
  useEffect(() => {
    if (!open) stop();
  }, [open, stop]);
  if (!runtime.allowed) return null;
  const { thread, speaker } = runtime;
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent title="Personal Assistant Agent" className="flex w-full max-w-md flex-col">
        <Link href="/assistant" className="mb-3 inline-block text-xs text-muted underline" onClick={() => onOpenChange(false)}>
          Open full page
        </Link>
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
          showSteps
          heading={false}
          speaker={{ enabled: speaker.enabled, onToggle: speaker.toggle }}
          listen={listenControls(runtime)}
        />
      </SheetContent>
    </Sheet>
  );
}
