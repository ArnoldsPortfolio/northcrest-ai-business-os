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
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent title="Personal Assistant Agent" className="flex w-full max-w-md flex-col">
        <Link href="/assistant" className="mb-3 inline-block text-xs text-muted underline" onClick={() => onOpenChange(false)}>
          Open full page
        </Link>
        <DeskChat onMic={voice.openVoice} />
      </SheetContent>
    </Sheet>
  );
}
