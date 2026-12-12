"use client";

import * as Menu from "@radix-ui/react-dropdown-menu";
import { LogOut, Search } from "lucide-react";
import { NotificationsMenu } from "./NotificationsMenu";
import { TenantSwitcher } from "./TenantSwitcher";
import { ThemeToggle } from "./ThemeToggle";
import { useSession } from "./session-context";

export function TopBar({ onOpenPalette }: { onOpenPalette: () => void }) {
  const { session, signOut } = useSession();
  const initials = session.userName
    .split(" ")
    .map((part) => part[0])
    .slice(0, 2)
    .join("");

  return (
    <header className="glass sticky top-0 z-30 shadow-[0_8px_24px_-12px_rgb(0_0_0/0.45)] flex items-center gap-2 border-x-0 sm:gap-3 border-t-0 px-4 py-2.5 md:px-6">
      <TenantSwitcher />
      <button
        type="button"
        onClick={onOpenPalette}
        aria-label="Search or jump to"
        className="ml-auto flex h-9 w-9 shrink-0 items-center justify-center gap-2 rounded-2xl sm:h-auto sm:w-auto sm:min-w-0 sm:max-w-sm sm:flex-1 sm:justify-start sm:px-3 sm:py-1.5 border border-line bg-ink/[0.03] text-left text-sm text-muted transition-colors duration-200 hover:bg-ink/[0.07]"
      >
        <Search size={14} aria-hidden />
        <span className="hidden flex-1 truncate sm:block">Search or jump to…</span>
        <kbd className="hidden rounded-lg sm:block border border-line px-1.5 py-0.5 text-[10px]">⌘K</kbd>
      </button>
      <ThemeToggle />
      <NotificationsMenu />
      <Menu.Root>
        <Menu.Trigger
          aria-label={`Account menu for ${session.userName}`}
          className="grid h-9 w-9 place-items-center rounded-2xl bg-ink text-xs font-bold text-paper shadow-[inset_0_1px_0_rgb(var(--bg)/0.35),0_4px_10px_rgb(0_0_0/0.4)]"
        >
          {initials}
        </Menu.Trigger>
        <Menu.Portal>
          <Menu.Content align="end" sideOffset={8} className="glass z-50 min-w-[200px] rounded-2xl bg-[var(--card)] p-1.5 shadow-2xl">
            <div className="px-2.5 py-2">
              <p className="text-sm font-medium">{session.userName}</p>
              <p className="text-xs capitalize text-muted">{session.role}</p>
            </div>
            <Menu.Separator className="my-1 h-px bg-line" />
            <Menu.Item
              onSelect={signOut}
              className="flex cursor-pointer items-center gap-2 rounded-xl px-2.5 py-2 text-sm outline-none data-[highlighted]:bg-ink/10"
            >
              <LogOut size={14} aria-hidden /> Sign out
            </Menu.Item>
          </Menu.Content>
        </Menu.Portal>
      </Menu.Root>
    </header>
  );
}
