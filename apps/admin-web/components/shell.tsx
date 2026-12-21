"use client";

import { Skeleton } from "@/components/ui/skeleton";
import { VoiceHost } from "@/features/assistant-voice/voice-host";
import { AssistantHost } from "@/features/assistant/components/AssistantHost";
import { AssistantRuntime } from "@/features/assistant/runtime";
import { PushRegistrar } from "@/features/native/PushRegistrar";
import { CommandPalette, usePaletteState } from "@/features/shell/CommandPalette";
import { FeatureGate } from "@/features/shell/FeatureGate";
import { MobileNav } from "@/features/shell/MobileNav";
import { Sidebar } from "@/features/shell/Sidebar";
import { TopBar } from "@/features/shell/TopBar";
import { isFullBleed } from "@/features/shell/nav";
import { SessionProvider } from "@/features/shell/session-context";
import { PortsProvider } from "@/lib/ports";
import { cn } from "@/lib/utils";
import { usePathname } from "next/navigation";

function ShellFrame({ children }: { children: React.ReactNode }) {
  const palette = usePaletteState();
  const pathname = usePathname();
  const home = isFullBleed(pathname);
  return (
    <VoiceHost>
      <div className="flex min-h-screen min-w-0">
        <Sidebar />
        <div className="flex min-w-0 flex-1 flex-col">
          {home ? null : <TopBar onOpenPalette={() => palette.setOpen(true)} />}
          <main className={cn("min-w-0 flex-1", home ? "px-4 pb-3 pt-3" : "p-3 sm:p-4 md:p-6", "max-md:pb-24")}>
            <FeatureGate>{children}</FeatureGate>
          </main>
        </div>
        <MobileNav />
        <PushRegistrar />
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
