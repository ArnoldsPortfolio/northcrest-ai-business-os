"use client";

import { useSession } from "@/features/shell/session-context";
import { usePorts } from "@/lib/ports";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { canUseAssistant } from "../access";
import { AssistantLauncher } from "./AssistantLauncher";
import { AssistantPanel } from "./AssistantPanel";

export function AssistantHost() {
  const { assistant } = usePorts();
  const { session } = useSession();
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const [count, setCount] = useState(0);
  const allowed = canUseAssistant(session.role);

  useEffect(() => {
    if (!allowed || open) return;
    assistant
      .status()
      .then((status) => setCount(status.openSuggestionCount))
      .catch(() => setCount(0));
  }, [allowed, assistant, open]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (!allowed) return;
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "j") {
        event.preventDefault();
        setOpen(true);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [allowed]);

  if (!allowed || pathname === "/assistant") return null;
  return (
    <>
      {open ? null : <AssistantLauncher count={count} onOpen={() => setOpen(true)} />}
      <AssistantPanel open={open} onOpenChange={setOpen} />
    </>
  );
}
