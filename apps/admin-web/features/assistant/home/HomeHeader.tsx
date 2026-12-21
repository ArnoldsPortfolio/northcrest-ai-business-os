"use client";

import { AgentOrb } from "@/components/agent-orb/AgentOrb";
import type { OrbState } from "@/components/agent-orb/orb";
import { UserAvatar } from "@/components/user-avatar/UserAvatar";
import { requestDeskNav } from "@/features/shell/desk-nav";
import { useSession } from "@/features/shell/session-context";
import * as Menu from "@radix-ui/react-dropdown-menu";
import { LogOut, Menu as MenuIcon } from "lucide-react";

export function HomeHeader({ state, status, extra }: { state: OrbState; status: string; extra?: React.ReactNode }) {
  const { session, signOut } = useSession();

  return (
    <header className="grid grid-cols-[1fr_auto_1fr] items-start gap-3 pb-4">
      <div>
        <button
          type="button"
          className="grid h-11 w-11 shrink-0 place-items-center rounded-full text-ink md:hidden"
          aria-label="Open navigation"
          aria-controls="desk-sidebar"
          onClick={() => requestDeskNav()}
        >
          <MenuIcon size={20} aria-hidden />
        </button>
      </div>
      <div className="flex flex-col items-center gap-1">
        <AgentOrb agent="assistant" state={state} size={96} />
        <h1 className="sr-only">Personal Assistant Agent</h1>
        <p className="text-sm text-muted">{status}</p>
      </div>
      <div className="flex items-center justify-end gap-2">
        {extra}
        <Menu.Root>
          <Menu.Trigger
            aria-label={`Account menu for ${session.userName}`}
            className="grid h-11 w-11 shrink-0 place-items-center overflow-hidden rounded-full border border-ink/20 text-xs font-semibold text-ink"
          >
            <UserAvatar name={session.userName} avatarUrl={session.avatarUrl} />
          </Menu.Trigger>
          <Menu.Portal>
            <Menu.Content align="end" sideOffset={8} className="glass z-50 min-w-[180px] rounded-2xl glass-card p-1.5">
              <div className="px-2.5 py-2">
                <p className="text-sm font-medium">{session.userName}</p>
                <p className="text-xs capitalize text-muted">{session.role}</p>
              </div>
              <Menu.Item
                onSelect={() => void signOut()}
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
