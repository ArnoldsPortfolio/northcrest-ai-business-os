"use client";

import { cn } from "@/lib/utils";
import { Hexagon } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { DESK_NAV, type NavItem, WORK_NAV, isActive } from "./nav";

function NavGroup({ title, items, pathname }: { title: string; items: NavItem[]; pathname: string }) {
  return (
    <div>
      <p className="px-3 pb-1 pt-4 text-[10px] font-semibold uppercase tracking-[0.16em] text-muted/70">{title}</p>
      <ul className="space-y-0.5">
        {items.map((item) => {
          const Icon = item.icon;
          const active = isActive(pathname, item.href);
          return (
            <li key={item.href}>
              <Link
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "group flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm transition-colors duration-200",
                  active
                    ? "bg-copper/20 text-ink shadow-[inset_0_0_0_1px_rgba(129,140,248,0.35)]"
                    : "text-muted hover:bg-white/5 hover:text-ink",
                )}
              >
                <Icon
                  size={16}
                  className={cn("transition-colors duration-200", active ? "text-indigo" : "group-hover:text-indigo")}
                  aria-hidden
                />
                {item.label}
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
  return (
    <aside className="glass hidden w-60 shrink-0 flex-col border-y-0 border-l-0 px-3 py-4 md:flex md:min-h-screen">
      <Link href="/dashboard" className="flex items-center gap-2.5 px-3 pb-2">
        <span className="grid h-8 w-8 place-items-center rounded-xl bg-gradient-to-br from-indigo-500 to-teal-400 text-[#050813]">
          <Hexagon size={16} strokeWidth={2.6} aria-hidden />
        </span>
        <span>
          <span className="block text-sm font-semibold leading-tight">North Crest</span>
          <span className="block text-[11px] text-muted">Business OS desk</span>
        </span>
      </Link>
      <nav aria-label="Primary" className="flex-1">
        <NavGroup title="Desk" items={DESK_NAV} pathname={pathname} />
        <NavGroup title="Work" items={WORK_NAV} pathname={pathname} />
      </nav>
    </aside>
  );
}

export function MobileNav() {
  const pathname = usePathname();
  return (
    <nav aria-label="Primary" className="flex gap-1 overflow-x-auto border-b border-line px-3 py-2 md:hidden">
      {[...DESK_NAV, ...WORK_NAV].map((item) => (
        <Link
          key={item.href}
          href={item.href}
          aria-current={isActive(pathname, item.href) ? "page" : undefined}
          className={cn(
            "whitespace-nowrap rounded-xl px-3 py-1.5 text-xs",
            isActive(pathname, item.href) ? "bg-copper/25 text-ink" : "text-muted",
          )}
        >
          {item.label}
        </Link>
      ))}
    </nav>
  );
}
