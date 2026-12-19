"use client";

import { useSession } from "@/features/shell/session-context";
import { usePorts } from "@/lib/ports";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { canUseAssistant } from "../access";
import { useAssistantRuntime } from "../runtime";
import { AssistantLauncher } from "./AssistantLauncher";
import { AssistantPanel } from "./AssistantPanel";
import { ListenButton } from "./ListenButton";
import { VoicePhaser } from "./VoicePhaser";

export function AssistantHost() {
  const { assistant } = usePorts();
  const { session } = useSession();
  const pathname = usePathname();
  const runtime = useAssistantRuntime();
  const [count, setCount] = useState(0);
  const allowed = canUseAssistant(session.role);

  useEffect(() => {
    if (!allowed || runtime.panelOpen) return;
    assistant
      .status()
      .then((status) => setCount(status.openSuggestionCount))
      .catch(() => setCount(0));
  }, [allowed, assistant, runtime.panelOpen]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (!allowed) return;
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "j") {
        event.preventDefault();
        runtime.setPanelOpen(true);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [allowed, runtime.setPanelOpen]);

  if (!allowed || pathname === "/" || pathname === "/assistant" || pathname.startsWith("/agents")) return null;
  const showPhaser = runtime.speaker.speaking || runtime.phase === "listening";
  return (
    <>
      {runtime.panelOpen ? null : (
        <div className="fixed bottom-6 right-20 max-md:bottom-24 z-[45] flex items-center gap-2">
          {showPhaser ? (
            <div className="rounded-2xl border border-line bg-paper px-3 py-2">
              <VoicePhaser
                mode={runtime.speaker.speaking ? "speaking" : "listening"}
                readBars={runtime.readBars}
                readLevel={runtime.readLevel}
                reducedMotion={runtime.reducedMotion}
              />
            </div>
          ) : null}
          <ListenButton phase={runtime.phase} onToggle={runtime.toggleListen} agent="assistant" />
        </div>
      )}
      <AssistantLauncher count={count} open={runtime.panelOpen} onOpen={() => runtime.setPanelOpen(!runtime.panelOpen)} />
      <AssistantPanel open={runtime.panelOpen} onOpenChange={runtime.setPanelOpen} />
    </>
  );
}
