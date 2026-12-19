"use client";

import { EmptyState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { toNotifications } from "@/features/fleet/view-models";
import { relativeTime } from "@/features/shared/time";
import { usePorts } from "@/lib/ports";
import { useResource } from "@/lib/use-resource";
import { cn } from "@/lib/utils";
import * as Popover from "@radix-ui/react-popover";
import { Bell } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";

const STORAGE_KEY = "nc-read-notifications";

function loadRead(): Set<string> {
  try {
    return new Set(JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "[]") as string[]);
  } catch {
    return new Set();
  }
}

export function NotificationsMenu() {
  const { fleet } = usePorts();
  const feed = useResource(() => fleet.getUpdates(), "notifications", 30_000);
  const [read, setRead] = useState<Set<string>>(new Set());
  useEffect(() => setRead(loadRead()), []);

  const items = useMemo(() => (feed.data ? toNotifications(feed.data) : []), [feed.data]);
  const unread = items.filter((item) => !read.has(item.id)).length;

  const markAllRead = useCallback(() => {
    const next = new Set([...read, ...items.map((item) => item.id)]);
    setRead(next);
    localStorage.setItem(STORAGE_KEY, JSON.stringify([...next]));
  }, [read, items]);

  return (
    <Popover.Root>
      <Popover.Trigger
        aria-label={unread > 0 ? `Notifications, ${unread} unread` : "Notifications"}
        className="relative grid h-11 w-11 place-items-center rounded-2xl border border-line text-muted transition-colors duration-200 hover:bg-ink/[0.08] hover:text-ink xl:h-9 xl:w-9"
      >
        <Bell size={16} aria-hidden />
        {unread > 0 ? (
          <span className="absolute -right-1 -top-1 grid h-4 min-w-4 place-items-center rounded-full bg-accent px-1 text-[10px] font-bold text-white">
            {unread}
          </span>
        ) : null}
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          align="end"
          sideOffset={8}
          className="glass z-50 w-[360px] max-w-[92vw] rounded-2xl bg-[var(--card)] p-3 shadow-2xl"
        >
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-sm font-semibold">Notifications</h2>
            <button
              type="button"
              className="text-xs text-ink hover:underline disabled:text-muted"
              disabled={unread === 0}
              onClick={markAllRead}
            >
              Mark all read
            </button>
          </div>
          {feed.status === "error" ? (
            <p role="alert" className="py-6 text-center text-xs text-ink">
              Notifications could not load.
            </p>
          ) : null}
          {feed.status === "ready" && items.length === 0 ? (
            <EmptyState title="All quiet" hint="Anything that needs a person shows up here." />
          ) : null}
          <ul className="max-h-[360px] space-y-1.5 overflow-y-auto">
            {items.map((item) => (
              <li key={item.id} className={cn("rounded-xl px-3 py-2 text-xs", read.has(item.id) ? "opacity-60" : "bg-ink/[0.04]")}>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium">{item.title}</span>
                  <Badge tone={item.tone}>{item.tone === "bad" ? "error" : "review"}</Badge>
                </div>
                <p className="mt-1 text-muted">{item.detail}</p>
                <p className="mt-1 text-[10px] text-muted/70">{relativeTime(item.at, Date.now())}</p>
              </li>
            ))}
          </ul>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}
