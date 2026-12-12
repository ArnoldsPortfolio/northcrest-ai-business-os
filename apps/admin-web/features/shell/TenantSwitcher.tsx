"use client";

import * as Menu from "@radix-ui/react-dropdown-menu";
import { Building2, Check, ChevronsUpDown } from "lucide-react";
import { useSession } from "./session-context";

/** Lists only the tenants this session may act for. With one tenant it is a plain label. */
export function TenantSwitcher() {
  const { session, switchTenant } = useSession();
  const active = session.tenants.find((tenant) => tenant.id === session.activeTenantId);
  const label = active?.name ?? "Company";

  if (session.tenants.length < 2) {
    return (
      <div className="flex items-center gap-2 rounded-2xl border border-line px-3 py-1.5 text-sm">
        <Building2 size={14} className="text-ink" aria-hidden /> {label}
      </div>
    );
  }
  return (
    <Menu.Root>
      <Menu.Trigger
        aria-label={`Company: ${label}. Switch company`}
        className="flex min-w-0 items-center gap-2 rounded-2xl border border-line bg-ink/[0.03] px-3 py-1.5 text-sm transition-colors duration-200 hover:bg-ink/[0.08]"
      >
        <Building2 size={14} className="text-ink" aria-hidden />
        <span className="max-w-[110px] truncate sm:max-w-[200px]">{label}</span>
        <ChevronsUpDown size={13} className="text-muted" aria-hidden />
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Content align="start" sideOffset={8} className="glass z-50 min-w-[240px] rounded-2xl bg-[var(--card)] p-1.5 shadow-2xl">
          <Menu.Label className="px-2.5 py-1.5 text-[11px] uppercase tracking-wider text-muted">Your companies</Menu.Label>
          {session.tenants.map((tenant) => (
            <Menu.Item
              key={tenant.id}
              onSelect={() => switchTenant(tenant.id)}
              className="flex cursor-pointer items-center justify-between gap-3 rounded-xl px-2.5 py-2 text-sm outline-none data-[highlighted]:bg-ink/10"
            >
              {tenant.name}
              {tenant.id === session.activeTenantId ? <Check size={14} className="text-ink" aria-hidden /> : null}
            </Menu.Item>
          ))}
        </Menu.Content>
      </Menu.Portal>
    </Menu.Root>
  );
}
