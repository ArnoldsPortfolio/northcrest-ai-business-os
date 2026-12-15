"use client";

import { Skeleton } from "@/components/ui/skeleton";
import { VoiceHost } from "@/features/assistant-voice/voice-host";
import { AssistantHost } from "@/features/assistant/components/AssistantHost";
import { AssistantRuntime } from "@/features/assistant/runtime";
import { CommandPalette, usePaletteState } from "@/features/shell/CommandPalette";
import { MobileNav, Sidebar } from "@/features/shell/Sidebar";
import { TopBar } from "@/features/shell/TopBar";
import { SessionProvider } from "@/features/shell/session-context";
import { PortsProvider } from "@/lib/ports";

function ShellFrame({ children }: { children: React.ReactNode }) {
  const palette = usePaletteState();
  return (
    <VoiceHost>
      <div className="flex min-h-screen">
        <Sidebar />
        <div className="flex min-w-0 flex-1 flex-col">
          <TopBar onOpenPalette={() => palette.setOpen(true)} />
          <MobileNav />
          <main className="flex-1 p-4 pb-24 md:p-6 md:pb-6">{children}</main>
        </div>
        <AssistantHost />
        <CommandPalette open={palette.open} onOpenChange={palette.setOpen} />
      </div>
    </VoiceHost>
  );
}

export function Shell({ children }: { children: React.ReactNode }) {
  return (
    <PortsProvider>
      <SessionProvider fallback={<Skeleton className="m-6 h-[80vh]" />}>
        <AssistantRuntime>
          <ShellFrame>{children}</ShellFrame>
        </AssistantRuntime>
      </SessionProvider>
    </PortsProvider>
  );
}
