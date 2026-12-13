"use client";

import { Sheet, SheetContent } from "@/components/ui/sheet";
import { usePorts } from "@/lib/ports";
import Link from "next/link";
import { useEffect } from "react";
import { useAssistantThread } from "../hooks/use-assistant-thread";
import { useReplySpeaker } from "../hooks/use-reply-speaker";
import { ChatColumn } from "./ChatColumn";

export function AssistantPanel({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const { assistant, voice } = usePorts();
  const speaker = useReplySpeaker(voice);
  const thread = useAssistantThread(assistant, open, speaker.playback);
  useEffect(() => {
    if (!open) speaker.stop();
  }, [open, speaker.stop]);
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
        />
      </SheetContent>
    </Sheet>
  );
}
