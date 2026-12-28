"use client";

import { useSession } from "@/features/shell/session-context";
import { cn } from "@/lib/utils";
import { Menu } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { requestDeskNav } from "./desk-nav";
import { isActive, mobileNavItems } from "./nav";

/** A floating pill of the main places, for phones only. More opens the full menu. */
export function MobileNav() {
  const pathname = usePathname();
  const { session } = useSession();
  const items = mobileNavItems(session.role, session.features);
  return (
    <nav
      aria-label="Quick navigation"
      className="fixed inset-x-3 bottom-[calc(0.75rem+env(safe-area-inset-bottom))] z-30 mx-auto max-w-sm md:hidden"
    >
      <ul className="glass flex items-center justify-between gap-1 rounded-full border border-line p-1.5 shadow-[0_12px_32px_-12px_rgb(0_0_0/0.6)]">
        {items.map((item) => {
          const Icon = item.icon;
          const active = isActive(pathname, item.href);
          return (
            <li key={item.href} className="min-w-0 flex-1">
              <Link
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "flex min-h-12 flex-col items-center justify-center gap-0.5 rounded-full px-1 text-[11px] leading-none transition-colors duration-200",
                  active ? "bg-accent-strong text-white" : "text-muted hover:text-ink",
                )}
              >
                <Icon size={18} aria-hidden />
                <span className="truncate">{item.label}</span>
              </Link>
            </li>
          );
        })}
        <li className="min-w-0 flex-1">
          <button
            type="button"
            onClick={requestDeskNav}
            aria-controls="desk-sidebar"
            className="flex min-h-12 w-full flex-col items-center justify-center gap-0.5 rounded-full px-1 text-[11px] leading-none text-muted hover:text-ink"
          >
            <Menu size={18} aria-hidden />
            <span>More</span>
          </button>
        </li>
      </ul>
    </nav>
  );
}
