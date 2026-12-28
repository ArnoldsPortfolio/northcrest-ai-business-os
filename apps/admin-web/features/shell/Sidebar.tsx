"use client";

import { AgentOrb } from "@/components/agent-orb/AgentOrb";
import { HUB_AGENTS } from "@/features/agents-hub/agents";
import { chatHref } from "@/features/agents-hub/chips";
import { TalkToAssistantButton } from "@/features/assistant-voice/VoiceChat";
import { useVoiceHost } from "@/features/assistant-voice/voice-host";
import { canUseAssistant } from "@/features/assistant/access";
import { useSession } from "@/features/shell/session-context";
import { cn } from "@/lib/utils";
import { ChevronDown, ChevronLeft, ChevronRight, Hexagon, Mic, PanelLeftClose, PanelLeftOpen } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Fragment, useEffect, useState } from "react";
import { onDeskNav } from "./desk-nav";
import { AGENT_APPROVALS, HOME_HREF, MORE_HREFS, type NavItem, isActive, navForRole } from "./nav";
import { readAgentsOpen, readCollapsed, writeAgentsOpen, writeCollapsed } from "./sidebar-preference";

const NARROW = "(max-width: 767px)";

function releaseScrollLock(): () => void {
  if (!window.matchMedia(NARROW).matches) return () => undefined;
  const previous = document.body.style.overflow;
  document.body.style.overflow = "hidden";
  return () => {
    document.body.style.overflow = previous;
  };
}

function NavLink({
  item,
  pathname,
  phoneOpen,
  collapsed,
  onNavigate,
  trailing,
}: {
  item: NavItem;
  pathname: string;
  phoneOpen: boolean;
  collapsed: boolean;
  onNavigate: () => void;
  trailing?: React.ReactNode;
}) {
  const Icon = item.icon;
  const active = isActive(pathname, item.href);
  return (
    <li className="relative">
      <Link
        href={item.href}
        onClick={onNavigate}
        aria-current={active ? "page" : undefined}
        aria-label={item.label}
        title={item.label}
        className={cn(
          "group flex min-h-11 items-center gap-2.5 rounded-xl px-3 py-2 text-sm transition-colors duration-200 xl:min-h-0",
          !phoneOpen && "max-md:justify-center max-md:px-2",
          collapsed && "md:justify-center md:px-2",
          active
            ? "bg-ink/10 text-ink shadow-[inset_0_1px_3px_rgb(0_0_0/0.35),inset_0_0_0_1px_rgb(var(--fg)/0.18)]"
            : "text-muted hover:bg-ink/5 hover:text-ink",
        )}
      >
        <Icon size={16} className={cn("shrink-0", active ? "text-ink" : "group-hover:text-ink")} aria-hidden />
        <span className={cn(!phoneOpen && "max-md:sr-only", collapsed && "md:sr-only")}>{item.label}</span>
      </Link>
      {trailing}
    </li>
  );
}

function AgentLinks({
  pathname,
  phoneOpen,
  collapsed,
  onNavigate,
}: { pathname: string; phoneOpen: boolean; collapsed: boolean; onNavigate: () => void }) {
  return (
    <ul
      id="agent-links"
      aria-label="Agents"
      className={cn("mb-1 ml-4 space-y-0.5 border-l border-ink/10 pl-2", !phoneOpen && "max-md:hidden", collapsed && "md:hidden")}
    >
      {HUB_AGENTS.map((agent) => {
        if (agent.placeholder || !agent.orb) {
          return (
            <li key={agent.key}>
              <Link
                href="/"
                onClick={onNavigate}
                title={`${agent.title} is on the way. Ask your Personal Assistant for now.`}
                className="flex min-h-10 items-center gap-2 px-2 py-1.5 text-sm text-muted xl:min-h-0"
              >
                <span aria-hidden className="h-6 w-6 shrink-0 rounded-full border border-dashed border-ink/30" />
                <span className="leading-tight">{agent.title}</span>
                <span className="ml-auto text-xs">Ask Assistant</span>
              </Link>
            </li>
          );
        }
        const href = chatHref(agent.key);
        const active = isActive(pathname, href);
        return (
          <li key={agent.key}>
            <Link
              href={href}
              onClick={onNavigate}
              aria-current={active ? "page" : undefined}
              className={cn(
                "flex min-h-10 items-center gap-2 rounded-lg px-2 py-1.5 text-sm transition-colors duration-200 xl:min-h-0",
                active ? "bg-ink/10 text-ink" : "text-muted hover:bg-ink/5 hover:text-ink",
              )}
            >
              <AgentOrb agent={agent.orb} state="idle" size={24} decorative />
              <span className="leading-tight">{agent.title}</span>
            </Link>
          </li>
        );
      })}
      <li>
        <Link
          href={AGENT_APPROVALS.href}
          onClick={onNavigate}
          aria-current={isActive(pathname, AGENT_APPROVALS.href) ? "page" : undefined}
          className={cn(
            "flex min-h-10 items-center gap-2 rounded-lg px-2 py-1.5 text-sm transition-colors duration-200 xl:min-h-0",
            isActive(pathname, AGENT_APPROVALS.href) ? "bg-ink/10 text-ink" : "text-muted hover:bg-ink/5 hover:text-ink",
          )}
        >
          <AGENT_APPROVALS.icon className="h-6 w-6 shrink-0 p-1" aria-hidden />
          <span className="leading-tight">{AGENT_APPROVALS.label}</span>
        </Link>
      </li>
    </ul>
  );
}

function NavGroup({
  title,
  items,
  pathname,
  phoneOpen,
  collapsed,
  onNavigate,
  agentList = false,
}: {
  title: string;
  items: NavItem[];
  pathname: string;
  phoneOpen: boolean;
  collapsed: boolean;
  onNavigate: () => void;
  agentList?: boolean;
}) {
  const [agentsOpen, setAgentsOpen] = useState(true);
  useEffect(() => setAgentsOpen(readAgentsOpen(window.localStorage)), []);
  function toggleAgents() {
    setAgentsOpen((open) => {
      writeAgentsOpen(window.localStorage, !open);
      return !open;
    });
  }
  return (
    <div>
      <p
        className={cn(
          "px-3 pb-1 pt-4 text-[10px] font-semibold uppercase tracking-[0.16em] text-muted",
          !phoneOpen && "max-md:hidden",
          collapsed && "md:hidden",
        )}
      >
        {title}
      </p>
      <ul className="space-y-0.5">
        {items.map((item) => (
          <Fragment key={item.href}>
            <NavLink
              item={item}
              pathname={pathname}
              phoneOpen={phoneOpen}
              collapsed={collapsed}
              onNavigate={onNavigate}
              trailing={
                agentList && item.href === "/agents" ? (
                  <button
                    type="button"
                    aria-expanded={agentsOpen}
                    aria-controls="agent-links"
                    aria-label={agentsOpen ? "Collapse agents" : "Expand agents"}
                    onClick={toggleAgents}
                    className={cn(
                      "absolute right-1.5 top-1/2 grid h-8 w-8 -translate-y-1/2 place-items-center rounded-lg text-muted hover:bg-ink/5 hover:text-ink",
                      !phoneOpen && "max-md:hidden",
                      collapsed && "md:hidden",
                    )}
                  >
                    <ChevronDown size={16} aria-hidden className={cn("transition-transform duration-200", !agentsOpen && "-rotate-90")} />
                  </button>
                ) : null
              }
            />
            {agentList && item.href === "/agents" && agentsOpen ? (
              <AgentLinks pathname={pathname} phoneOpen={phoneOpen} collapsed={collapsed} onNavigate={onNavigate} />
            ) : null}
          </Fragment>
        ))}
      </ul>
    </div>
  );
}

/** On a phone the floating bar (MobileNav) is the everyday nav and its More button opens this as a drawer. From 768px the sidebar stays in the page. */
export function Sidebar() {
  const pathname = usePathname();
  const voice = useVoiceHost();
  const { session } = useSession();
  const canTalk = canUseAssistant(session.role) && session.features.assistant !== false;
  const nav = navForRole(session.role, session.features);
  const workNav = nav.work.filter((item) => !MORE_HREFS.includes(item.href));
  const moreNav = nav.work.filter((item) => MORE_HREFS.includes(item.href));
  const moreOpen = moreNav.some((item) => isActive(pathname, item.href));
  const [collapsed, setCollapsed] = useState(true);
  const [ready, setReady] = useState(false);
  const [phoneOpen, setPhoneOpen] = useState(false);
  const collapsePhone = () => setPhoneOpen(false);

  useEffect(() => {
    setCollapsed(readCollapsed(window.localStorage));
    setReady(true);
  }, []);
  useEffect(() => {
    if (!ready) return;
    writeCollapsed(window.localStorage, collapsed);
  }, [collapsed, ready]);
  useEffect(() => onDeskNav(() => setPhoneOpen(true)), []);
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && !event.altKey && !event.shiftKey && event.key.toLowerCase() === "b") {
        event.preventDefault();
        setCollapsed((value) => !value);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  useEffect(() => {
    if (!phoneOpen) return undefined;
    return releaseScrollLock();
  }, [phoneOpen]);
  useEffect(() => {
    if (!phoneOpen) return undefined;
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") setPhoneOpen(false);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [phoneOpen]);

  return (
    <>
      {phoneOpen ? (
        <button type="button" aria-label="Close navigation" className="fixed inset-0 z-40 bg-black/60 md:hidden" onClick={collapsePhone} />
      ) : null}
      <aside
        id="desk-sidebar"
        className={cn(
          "glass flex shrink-0 flex-col border-y-0 border-l-0 py-3",
          !phoneOpen && "max-md:hidden",
          phoneOpen
            ? "fixed inset-y-0 left-0 z-50 w-60 px-3 shadow-2xl max-md:!glass-card max-md:backdrop-blur-none"
            : "sticky top-0 z-40 h-dvh w-[4.25rem] px-1.5",
          "md:sticky md:top-0 md:z-auto md:h-dvh md:overflow-y-auto md:py-4 md:shadow-[8px_0_32px_-12px_rgb(0_0_0/0.45)]",
          collapsed ? "md:w-[4.5rem] md:px-2" : "md:w-60 md:px-3",
        )}
      >
        <button
          type="button"
          aria-expanded={!collapsed}
          aria-controls="desk-sidebar"
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          title="Toggle sidebar (Ctrl or Cmd + B)"
          onClick={() => setCollapsed((value) => !value)}
          className={cn(
            "mb-2 hidden h-9 w-9 items-center justify-center rounded-xl text-muted hover:bg-ink/5 hover:text-ink md:flex",
            collapsed ? "mx-auto" : "ml-auto",
          )}
        >
          {collapsed ? <ChevronRight size={18} aria-hidden /> : <ChevronLeft size={18} aria-hidden />}
        </button>
        <button
          type="button"
          className={cn(
            "mb-1 flex min-h-11 w-full items-center gap-2 rounded-xl text-sm text-muted hover:bg-ink/5 hover:text-ink md:hidden",
            phoneOpen ? "px-3" : "justify-center",
          )}
          aria-expanded={phoneOpen}
          aria-controls="desk-sidebar"
          onClick={() => setPhoneOpen((open) => !open)}
        >
          {phoneOpen ? <PanelLeftClose size={18} aria-hidden /> : <PanelLeftOpen size={18} aria-hidden />}
          <span className={phoneOpen ? undefined : "sr-only"}>{phoneOpen ? "Collapse" : "Expand navigation"}</span>
        </button>
        <Link
          href={HOME_HREF}
          onClick={collapsePhone}
          className={cn(
            "flex min-h-11 items-center gap-2.5 rounded-xl px-3 xl:min-h-0",
            !phoneOpen && "max-md:justify-center max-md:px-0",
            collapsed && "md:justify-center md:px-0",
          )}
          aria-label="North Crest"
        >
          <span className="grid h-8 w-8 shrink-0 place-items-center rounded-xl bg-accent-strong text-white">
            <Hexagon size={16} strokeWidth={2.6} aria-hidden />
          </span>
          <span className={cn(!phoneOpen && "max-md:sr-only", collapsed && "md:sr-only")}>
            <span className="block text-sm font-semibold leading-tight">North Crest</span>
            <span className="block text-[11px] text-muted">Business OS desk</span>
          </span>
        </Link>
        <nav aria-label="Primary" className="min-h-0 flex-1 overflow-y-auto">
          <NavGroup
            title="Desk"
            items={nav.desk}
            pathname={pathname}
            phoneOpen={phoneOpen}
            collapsed={collapsed}
            onNavigate={collapsePhone}
            agentList={canTalk}
          />
          <NavGroup
            title="Work"
            items={workNav}
            pathname={pathname}
            phoneOpen={phoneOpen}
            collapsed={collapsed}
            onNavigate={collapsePhone}
          />
          {moreNav.length > 0 ? (
            <details open={moreOpen} className={cn(!phoneOpen && "max-md:hidden", collapsed && "md:hidden")}>
              <summary className="flex min-h-10 cursor-pointer list-none items-center px-3 pt-4 text-[10px] font-semibold uppercase tracking-[0.16em] text-muted">
                More
              </summary>
              <ul className="space-y-0.5">
                {moreNav.map((item) => (
                  <NavLink
                    key={item.href}
                    item={item}
                    pathname={pathname}
                    phoneOpen={phoneOpen}
                    collapsed={collapsed}
                    onNavigate={collapsePhone}
                  />
                ))}
              </ul>
            </details>
          ) : null}
        </nav>
        <div className={cn(!phoneOpen && "max-md:hidden", collapsed && "md:hidden")}>
          <TalkToAssistantButton onTalk={voice.openVoice} />
        </div>
        {canTalk ? (
          <button
            type="button"
            aria-label="Talk to my assistant"
            onClick={voice.openVoice}
            className={cn(
              "mx-auto mb-2 grid h-11 w-11 place-items-center rounded-xl bg-accent-strong text-white",
              phoneOpen && "max-md:hidden",
              !collapsed && "md:hidden",
            )}
          >
            <Mic size={16} aria-hidden />
          </button>
        ) : null}
      </aside>
    </>
  );
}
