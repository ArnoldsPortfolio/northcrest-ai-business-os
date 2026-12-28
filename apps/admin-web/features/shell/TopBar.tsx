"use client";

import { UserAvatar } from "@/components/user-avatar/UserAvatar";
import * as Menu from "@radix-ui/react-dropdown-menu";
import { LogOut, Search } from "lucide-react";
import { NotificationsMenu } from "./NotificationsMenu";
import { TenantSwitcher } from "./TenantSwitcher";
import { ThemeToggle } from "./ThemeToggle";
import { useSession } from "./session-context";

export function TopBar({ onOpenPalette }: { onOpenPalette: () => void }) {
  const { session, signOut } = useSession();

  return (
    <header className="glass sticky top-0 z-30 flex min-w-0 flex-wrap items-center gap-2 border-x-0 border-t-0 px-3 py-2 shadow-[0_8px_24px_-12px_rgb(0_0_0/0.45)] sm:px-4 md:flex-nowrap md:px-6 md:py-2.5">
      <TenantSwitcher />
      <button
        type="button"
        onClick={onOpenPalette}
        aria-label="Search or jump to"
        className="order-last flex h-11 min-w-0 basis-full items-center gap-2 rounded-2xl border border-line bg-ink/[0.03] px-3 text-left text-sm text-muted transition-colors duration-200 hover:bg-ink/[0.07] sm:order-none sm:h-auto sm:max-w-sm sm:flex-1 sm:basis-auto sm:py-1.5"
      >
        <Search size={16} className="shrink-0" aria-hidden />
        <span className="flex-1 truncate">Search or jump to…</span>
        <kbd className="hidden shrink-0 rounded-lg border border-line px-1.5 py-0.5 text-[10px] sm:block">⌘K</kbd>
      </button>
      <div className="ml-auto flex shrink-0 items-center gap-1.5 sm:ml-0">
        <ThemeToggle />
        <NotificationsMenu />
        <Menu.Root>
          <Menu.Trigger
            aria-label={`Account menu for ${session.userName}`}
            className="grid h-11 w-11 place-items-center overflow-hidden rounded-2xl bg-accent-strong text-xs font-bold text-white shadow-[inset_0_1px_0_rgb(var(--bg)/0.35),0_4px_10px_rgb(0_0_0/0.4)] xl:h-9 xl:w-9"
          >
            <UserAvatar name={session.userName} avatarUrl={session.avatarUrl} />
          </Menu.Trigger>
          <Menu.Portal>
            <Menu.Content align="end" sideOffset={8} className="glass z-50 min-w-[200px] rounded-2xl glass-card p-1.5 shadow-2xl">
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
      </div>
    </header>
  );
}
