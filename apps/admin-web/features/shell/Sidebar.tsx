"use client";

import { cn } from "@/lib/utils";
import { Hexagon, PanelLeftClose, PanelLeftOpen } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { DESK_NAV, type NavItem, WORK_NAV, isActive } from "./nav";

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
  expanded,
  onNavigate,
}: {
  item: NavItem;
  pathname: string;
  expanded: boolean;
  onNavigate: () => void;
}) {
  const Icon = item.icon;
  const active = isActive(pathname, item.href);
  return (
    <li>
      <Link
        href={item.href}
        onClick={onNavigate}
        aria-current={active ? "page" : undefined}
        title={item.label}
        className={cn(
          "group flex min-h-11 items-center gap-2.5 rounded-xl px-3 py-2 text-sm transition-colors duration-200 xl:min-h-0",
          !expanded && "max-md:justify-center max-md:px-0",
          active
            ? "bg-ink/10 text-ink shadow-[inset_0_1px_3px_rgb(0_0_0/0.35),inset_0_0_0_1px_rgb(var(--fg)/0.18)]"
            : "text-muted hover:bg-ink/5 hover:text-ink",
        )}
      >
        <Icon
          size={16}
          className={cn("shrink-0 transition-colors duration-200", active ? "text-ink" : "group-hover:text-ink")}
          aria-hidden
        />
        <span className={expanded ? "truncate" : "max-md:sr-only md:truncate"}>{item.label}</span>
      </Link>
    </li>
  );
}

function NavGroup({
  title,
  items,
  pathname,
  expanded,
  onNavigate,
}: {
  title: string;
  items: NavItem[];
  pathname: string;
  expanded: boolean;
  onNavigate: () => void;
}) {
  return (
    <div>
      <p className={cn("px-3 pb-1 pt-4 text-[10px] font-semibold uppercase tracking-[0.16em] text-muted/70", !expanded && "max-md:hidden")}>
        {title}
      </p>
      <ul className="space-y-0.5">
        {items.map((item) => (
          <NavLink key={item.href} item={item} pathname={pathname} expanded={expanded} onNavigate={onNavigate} />
        ))}
      </ul>
    </div>
  );
}

/** Desktop sidebar. Below the tablet breakpoint it stays on screen as an icon rail and can expand to the same labels. */
export function Sidebar() {
  const pathname = usePathname();
  const [expanded, setExpanded] = useState(false);
  const collapse = () => setExpanded(false);

  useEffect(() => {
    if (!expanded) return undefined;
    return releaseScrollLock();
  }, [expanded]);

  useEffect(() => {
    if (!expanded) return undefined;
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") setExpanded(false);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [expanded]);

  return (
    <>
      {expanded ? <div className="w-[4.25rem] shrink-0 md:hidden" aria-hidden /> : null}
      {expanded ? (
        <button type="button" aria-label="Close navigation" className="fixed inset-0 z-40 bg-ink/40 md:hidden" onClick={collapse} />
      ) : null}
      <aside
        id="desk-sidebar"
        className={cn(
          "glass flex shrink-0 flex-col border-y-0 border-l-0 py-3",
          expanded ? "fixed inset-y-0 left-0 z-50 w-60 px-3 shadow-2xl" : "sticky top-0 z-40 h-dvh w-[4.25rem] px-1.5",
          "md:static md:inset-auto md:z-auto md:h-auto md:min-h-screen md:w-60 md:px-3 md:py-4 md:shadow-[8px_0_32px_-12px_rgb(0_0_0/0.45)]",
        )}
      >
        <button
          type="button"
          className={cn(
            "mb-1 flex min-h-11 w-full items-center gap-2 rounded-xl text-sm text-muted hover:bg-ink/5 hover:text-ink md:hidden",
            expanded ? "px-3" : "justify-center",
          )}
          aria-expanded={expanded}
          aria-controls="desk-sidebar"
          onClick={() => setExpanded((open) => !open)}
        >
          {expanded ? <PanelLeftClose size={18} aria-hidden /> : <PanelLeftOpen size={18} aria-hidden />}
          <span className={expanded ? undefined : "sr-only"}>{expanded ? "Collapse" : "Expand navigation"}</span>
        </button>
        <Link
          href="/dashboard"
          onClick={collapse}
          className={cn("flex min-h-11 items-center gap-2.5 rounded-xl px-3 xl:min-h-0", !expanded && "max-md:justify-center max-md:px-0")}
        >
          <span className="grid h-8 w-8 shrink-0 place-items-center rounded-xl bg-ink text-paper">
            <Hexagon size={16} strokeWidth={2.6} aria-hidden />
          </span>
          <span className={expanded ? undefined : "max-md:sr-only"}>
            <span className="block text-sm font-semibold leading-tight">North Crest</span>
            <span className="block text-[11px] text-muted">Business OS desk</span>
          </span>
        </Link>
        <nav aria-label="Primary" className="min-h-0 flex-1 overflow-y-auto">
          <NavGroup title="Desk" items={DESK_NAV} pathname={pathname} expanded={expanded} onNavigate={collapse} />
          <NavGroup title="Work" items={WORK_NAV} pathname={pathname} expanded={expanded} onNavigate={collapse} />
        </nav>
      </aside>
    </>
  );
}
