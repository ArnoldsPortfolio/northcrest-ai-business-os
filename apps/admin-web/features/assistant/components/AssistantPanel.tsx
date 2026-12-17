"use client";

import { Sheet, SheetContent } from "@/components/ui/sheet";
import { DeskChat } from "@/features/assistant-voice/DeskChat";
import { useVoiceHost } from "@/features/assistant-voice/voice-host";
import Link from "next/link";
import { useEffect } from "react";
import { useAssistantRuntime } from "../runtime";

export function AssistantPanel({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const runtime = useAssistantRuntime();
  const voice = useVoiceHost();
  const stop = runtime.speaker.stop;
  useEffect(() => {
    if (!open) stop();
  }, [open, stop]);
  if (!runtime.allowed) return null;
  return (
    <Sheet open={open} onOpenChange={onOpenChange} modal={false}>
      <SheetContent
        title="Personal Assistant Agent"
        overlay={false}
        // The dashboard stays visible and clickable. Close with the X or Escape.
        onInteractOutside={(event) => event.preventDefault()}
        className="flex w-full max-w-md flex-col !overflow-hidden !bg-[var(--card)] backdrop-blur-none"
      >
        <Link href="/" className="mb-3 inline-block text-xs text-muted underline" onClick={() => onOpenChange(false)}>
          Open full page
        </Link>
        <DeskChat onMic={voice.openVoice} />
      </SheetContent>
    </Sheet>
  );
}
