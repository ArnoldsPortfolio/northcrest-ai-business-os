"use client";

import { Sheet, SheetContent } from "@/components/ui/sheet";
import { usePorts } from "@/lib/ports";
import Link from "next/link";
import { useAssistantThread } from "../hooks/use-assistant-thread";
import { ChatColumn } from "./ChatColumn";

export function AssistantPanel({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const { assistant } = usePorts();
  const thread = useAssistantThread(assistant, open);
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
        />
      </SheetContent>
    </Sheet>
  );
}
