"use client";

import { cn } from "@/lib/utils";
import { Hexagon } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { DESK_NAV, MOBILE_NAV, type NavItem, WORK_NAV, isActive } from "./nav";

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
                    ? "bg-ink/10 text-ink shadow-[inset_0_1px_3px_rgb(0_0_0/0.35),inset_0_0_0_1px_rgb(var(--fg)/0.18)]"
                    : "text-muted hover:bg-ink/5 hover:text-ink",
                )}
              >
                <Icon
                  size={16}
                  className={cn("transition-colors duration-200", active ? "text-ink" : "group-hover:text-ink")}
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
  const work = WORK_NAV;
  return (
    <aside className="glass hidden w-60 shadow-[8px_0_32px_-12px_rgb(0_0_0/0.45)] shrink-0 flex-col border-y-0 border-l-0 px-3 py-4 md:flex md:min-h-screen">
      <Link href="/dashboard" className="flex items-center gap-2.5 px-3 pb-2">
        <span className="grid h-8 w-8 place-items-center rounded-xl bg-ink text-paper">
          <Hexagon size={16} strokeWidth={2.6} aria-hidden />
        </span>
        <span>
          <span className="block text-sm font-semibold leading-tight">North Crest</span>
          <span className="block text-[11px] text-muted">Business OS desk</span>
        </span>
      </Link>
      <nav aria-label="Primary" className="flex-1">
        <NavGroup title="Desk" items={DESK_NAV} pathname={pathname} />
        <NavGroup title="Work" items={work} pathname={pathname} />
      </nav>
    </aside>
  );
}

function mobileLabel(label: string): string {
  return label === "Command Center" ? "Home" : label;
}

function MobileBarLink({ item, pathname }: { item: NavItem; pathname: string }) {
  const active = isActive(pathname, item.href);
  const Icon = item.icon;
  return (
    <Link
      href={item.href}
      aria-current={active ? "page" : undefined}
      className={cn(
        "flex min-h-11 min-w-0 flex-1 flex-col items-center justify-center gap-0.5 rounded-xl px-0.5 py-1.5 text-center text-[10px] leading-tight transition-all duration-200",
        active ? "bg-ink/10 text-ink shadow-[inset_0_1px_3px_rgb(0_0_0/0.35)]" : "text-muted",
      )}
    >
      <Icon className="h-5 w-5 shrink-0" aria-hidden />
      <span className="w-full truncate">{mobileLabel(item.label)}</span>
    </Link>
  );
}

export function MobileNav() {
  const pathname = usePathname();
  return (
    <nav
      aria-label="Primary"
      className="glass fixed inset-x-0 bottom-0 z-40 flex border-x-0 border-b-0 px-1 pb-[max(0.5rem,env(safe-area-inset-bottom))] pt-2 shadow-[0_-8px_24px_-12px_rgb(0_0_0/0.45)] md:hidden"
    >
      {MOBILE_NAV.map((item) => (
        <MobileBarLink key={item.href} item={item} pathname={pathname} />
      ))}
    </nav>
  );
}
