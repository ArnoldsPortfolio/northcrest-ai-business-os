import {
  Bot,
  CalendarRange,
  Hexagon,
  Inbox,
  Layers,
  LayoutDashboard,
  type LucideIcon,
  Receipt,
  Settings,
  Sparkles,
  Star,
  UsersRound,
  Workflow,
} from "lucide-react";

export type NavItem = { href: string; label: string; icon: LucideIcon };

export const DESK_NAV: NavItem[] = [
  { href: "/dashboard", label: "Command Center", icon: LayoutDashboard },
  { href: "/agents", label: "Agents", icon: Bot },
  { href: "/fleets", label: "Fleets", icon: Layers },
  { href: "/engineers", label: "Engineers", icon: UsersRound },
];

export const WORK_NAV: NavItem[] = [
  { href: "/inbox", label: "Inbox", icon: Inbox },
  { href: "/pipeline", label: "Pipeline", icon: Hexagon },
  { href: "/workflows", label: "Workflows", icon: Workflow },
  { href: "/dispatch", label: "Dispatch", icon: CalendarRange },
  { href: "/invoices", label: "Invoices", icon: Receipt },
  { href: "/reviews", label: "Reviews", icon: Star },
  { href: "/onboarding", label: "Onboarding", icon: Sparkles },
  { href: "/settings", label: "Settings", icon: Settings },
];

function requireNavItem(items: readonly NavItem[], href: string): NavItem {
  const item = items.find((candidate) => candidate.href === href);
  if (!item) throw new Error(`Nav is missing ${href}`);
  return item;
}

/** Phone bottom bar. Desk destinations, plus Workflows from the work group. */
export const MOBILE_NAV: NavItem[] = [...DESK_NAV, requireNavItem(WORK_NAV, "/workflows")];

export const ALL_NAV: NavItem[] = [...DESK_NAV, ...WORK_NAV];

export function isActive(pathname: string, href: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}
