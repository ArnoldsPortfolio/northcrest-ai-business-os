"use client";

import { TalkToAssistantButton } from "@/features/assistant-voice/VoiceChat";
import { useVoiceHost } from "@/features/assistant-voice/voice-host";
import { cn } from "@/lib/utils";
import { ChevronLeft, ChevronRight, Hexagon } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { DESK_NAV, type NavItem, WORK_NAV, isActive } from "./nav";
import { readCollapsed, writeCollapsed } from "./sidebar-preference";

function NavGroup({ title, items, pathname, collapsed }: { title: string; items: NavItem[]; pathname: string; collapsed: boolean }) {
  return (
    <div>
      {collapsed ? null : <p className="px-3 pb-1 pt-4 text-[10px] font-semibold uppercase tracking-[0.16em] text-muted/70">{title}</p>}
      <ul className="space-y-0.5">
        {items.map((item) => {
          const Icon = item.icon;
          const active = isActive(pathname, item.href);
          return (
            <li key={item.href}>
              <Link
                href={item.href}
                aria-current={active ? "page" : undefined}
                aria-label={item.label}
                title={item.label}
                className={cn(
                  "group flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm transition-colors duration-200",
                  collapsed && "justify-center px-2",
                  active
                    ? "bg-ink/10 text-ink shadow-[inset_0_1px_3px_rgb(0_0_0/0.35),inset_0_0_0_1px_rgb(var(--fg)/0.18)]"
                    : "text-muted hover:bg-ink/5 hover:text-ink",
                )}
              >
                <Icon
                  size={16}
                  className={cn("transition-colors duration-200", active ? "text-ink" : "group-hover:text-ink")}
                  aria-hidden
                />
                {collapsed ? <span className="sr-only">{item.label}</span> : item.label}
              </Link>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export function Sidebar() {
  const pathname = usePathname();
  const voice = useVoiceHost();
  const [collapsed, setCollapsed] = useState(false);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    setCollapsed(readCollapsed(window.localStorage));
    setReady(true);
  }, []);
  useEffect(() => {
    if (!ready) return;
    writeCollapsed(window.localStorage, collapsed);
  }, [collapsed, ready]);
  return (
    <aside
      id="desk-sidebar"
      className={cn(
        "glass hidden shrink-0 flex-col border-y-0 border-l-0 py-4 shadow-[8px_0_32px_-12px_rgb(0_0_0/0.45)] motion-safe:transition-[width] md:flex md:min-h-screen",
        collapsed ? "w-[4.5rem] px-2" : "w-60 px-3",
      )}
    >
      <Link
        href="/dashboard"
        className={cn("flex items-center gap-2.5 px-3 pb-2", collapsed && "justify-center px-0")}
        aria-label="North Crest"
      >
        <span className="grid h-8 w-8 place-items-center rounded-xl bg-ink text-paper">
          <Hexagon size={16} strokeWidth={2.6} aria-hidden />
        </span>
        {collapsed ? null : (
          <span>
            <span className="block text-sm font-semibold leading-tight">North Crest</span>
            <span className="block text-[11px] text-muted">Business OS desk</span>
          </span>
        )}
      </Link>
      <nav aria-label="Primary" className="flex-1">
        <NavGroup title="Desk" items={DESK_NAV} pathname={pathname} collapsed={collapsed} />
        <NavGroup title="Work" items={WORK_NAV} pathname={pathname} collapsed={collapsed} />
      </nav>
      <TalkToAssistantButton onTalk={voice.openVoice} />
      <button
        type="button"
        aria-expanded={!collapsed}
        aria-controls="desk-sidebar"
        aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
        onClick={() => setCollapsed((value) => !value)}
        className="mt-3 flex items-center justify-center gap-2 rounded-xl px-2 py-2 text-sm text-muted hover:bg-ink/5 hover:text-ink"
      >
        {collapsed ? <ChevronRight size={16} aria-hidden /> : <ChevronLeft size={16} aria-hidden />}
        {collapsed ? null : <span>Collapse</span>}
      </button>
    </aside>
  );
}

export function MobileNav() {
  const pathname = usePathname();
  const voice = useVoiceHost();
  return (
    <nav
      aria-label="Primary"
      className="glass fixed inset-x-0 bottom-0 z-40 flex justify-around border-x-0 border-b-0 px-2 pb-[max(0.5rem,env(safe-area-inset-bottom))] pt-2 shadow-[0_-8px_24px_-12px_rgb(0_0_0/0.45)] md:hidden"
    >
      {DESK_NAV.map((item) => {
        const active = isActive(pathname, item.href);
        return (
          <Link
            key={item.href}
            href={item.href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "flex min-w-16 flex-col items-center gap-0.5 rounded-xl px-3 py-1.5 text-[10px] transition-all duration-200",
              active ? "bg-ink/10 text-ink shadow-[inset_0_1px_3px_rgb(0_0_0/0.35)]" : "text-muted",
            )}
          >
            <item.icon className="h-5 w-5" aria-hidden />
            {item.label === "Command Center" ? "Home" : item.label}
          </Link>
        );
      })}
      <TalkToAssistantButton compact onTalk={voice.openVoice} />
    </nav>
  );
}
