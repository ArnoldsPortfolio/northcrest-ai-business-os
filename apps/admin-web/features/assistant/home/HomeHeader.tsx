"use client";

import { AgentOrb } from "@/components/agent-orb/AgentOrb";
import type { OrbState } from "@/components/agent-orb/orb";
import { requestDeskNav } from "@/features/shell/desk-nav";
import { useSession } from "@/features/shell/session-context";
import * as Menu from "@radix-ui/react-dropdown-menu";
import { LogOut, Menu as MenuIcon } from "lucide-react";

export function HomeHeader({ orb, state, extra }: { orb: boolean; state: OrbState; extra?: React.ReactNode }) {
  const { session, signOut } = useSession();
  const initials = session.userName
    .split(" ")
    .map((part) => part[0])
    .slice(0, 2)
    .join("");

  return (
    <header className="grid grid-cols-[2.75rem_1fr_2.75rem] items-center">
      <button
        type="button"
        className="grid h-11 w-11 place-items-center rounded-full text-ink md:hidden"
        aria-label="Open navigation"
        aria-controls="desk-sidebar"
        onClick={() => requestDeskNav()}
      >
        <MenuIcon size={20} aria-hidden />
      </button>
      <span className="hidden md:block" aria-hidden />
      <div className="flex items-center justify-center gap-2">
        {orb ? <AgentOrb agent="assistant" state={state} size={40} /> : null}
        <p className="text-sm font-semibold tracking-wide text-ink">North Crest</p>
      </div>
      <div className="flex items-center justify-end gap-2">
        {extra}
      <Menu.Root>
        <Menu.Trigger
          aria-label={`Account menu for ${session.userName}`}
          className="grid h-11 w-11 place-items-center justify-self-end rounded-full border border-ink/20 text-xs font-semibold text-ink"
        >
          {initials}
        </Menu.Trigger>
        <Menu.Portal>
          <Menu.Content align="end" sideOffset={8} className="glass z-50 min-w-[180px] rounded-2xl bg-[var(--card)] p-1.5">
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
