"use client";

import { canUseAssistant } from "@/features/assistant/access";
import type { AgentMetric } from "@/features/metrics/types";
import { usePorts } from "@/lib/ports";
import * as Dialog from "@radix-ui/react-dialog";
import { Command } from "cmdk";
import { Search } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { allowedByPlan, featureForPage } from "./nav";
import { buildEntries } from "./palette-entries";
import { useSession } from "./session-context";

export function CommandPalette({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const router = useRouter();
  const { metrics } = usePorts();
  const { session } = useSession();
  const [agents, setAgents] = useState<AgentMetric[]>([]);
  useEffect(() => {
    if (open)
      metrics
        .getAgentMetrics()
        .then(setAgents)
        .catch(() => setAgents([]));
  }, [open, metrics]);
  const entries = useMemo(() => {
    const built = buildEntries(agents).filter(
      (entry) => allowedByPlan(entry.href, session.features) && pageAllowed(entry.href, session.features),
    );
    if (canUseAssistant(session.role) && session.features.assistant !== false) return built;
    return built.filter((entry) => entry.href !== "/assistant");
  }, [agents, session.role, session.features]);
  const groups = useMemo(() => [...new Set(entries.map((entry) => entry.group))], [entries]);

  function go(href: string) {
    onOpenChange(false);
    router.push(href);
  }

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm" />
        <Dialog.Content
          aria-describedby={undefined}
          className="glass fixed left-1/2 top-[18%] z-50 w-[560px] max-w-[94vw] -translate-x-1/2 overflow-hidden rounded-2xl glass-card shadow-2xl"
        >
          <Dialog.Title className="sr-only">Command palette</Dialog.Title>
          <Command label="Command palette" loop>
            <div className="flex items-center gap-2 border-b border-line px-4">
              <Search size={15} className="text-muted" aria-hidden />
              <Command.Input
                autoFocus
                placeholder="Jump to a page or agent…"
                className="h-12 flex-1 bg-transparent text-sm outline-none focus-visible:outline-none placeholder:text-muted"
              />
            </div>
            <Command.List className="max-h-[360px] overflow-y-auto p-2">
              <Command.Empty className="px-3 py-8 text-center text-sm text-muted">Nothing matches. Try “agents”.</Command.Empty>
              {groups.map((group) => (
                <Command.Group
                  key={group}
                  heading={group}
                  className="[&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:py-1.5 [&_[cmdk-group-heading]]:text-[11px] [&_[cmdk-group-heading]]:uppercase [&_[cmdk-group-heading]]:tracking-wider [&_[cmdk-group-heading]]:text-muted"
                >
                  {entries
                    .filter((entry) => entry.group === group)
                    .map((entry) => (
                      <Command.Item
                        key={entry.id}
                        value={`${entry.label} ${entry.hint}`}
                        onSelect={() => go(entry.href)}
                        className="flex cursor-pointer items-center justify-between rounded-xl px-3 py-2 text-sm data-[selected=true]:bg-ink/10"
                      >
                        {entry.label}
                        <span className="text-xs text-muted">{entry.hint}</span>
                      </Command.Item>
                    ))}
                </Command.Group>
              ))}
            </Command.List>
          </Command>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export function useCommandShortcut(onToggle: () => void) {
  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      if (event.key.toLowerCase() !== "k" || !(event.metaKey || event.ctrlKey)) return;
      event.preventDefault();
      onToggle();
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [onToggle]);
}

export function usePaletteState() {
  const [open, setOpen] = useState(false);
  useCommandShortcut(() => setOpen((value) => !value));
  return { open, setOpen };
}

function pageAllowed(href: string, features: { [key: string]: boolean }): boolean {
  const feature = featureForPage(href);
  if (!feature) return true;
  return features[feature] !== false;
}
