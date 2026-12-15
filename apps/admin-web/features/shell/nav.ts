import {
  Bot,
  CalendarRange,
  Handshake,
  Hexagon,
  Inbox,
  Layers,
  LayoutDashboard,
  type LucideIcon,
  MessageSquare,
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
  { href: "/assistant", label: "Assistant", icon: MessageSquare },
  { href: "/agents", label: "Agents", icon: Bot },
  { href: "/fleets", label: "Fleets", icon: Layers },
  { href: "/engineers", label: "Engineers", icon: UsersRound },
];

export const WORK_NAV: NavItem[] = [
  { href: "/inbox", label: "Inbox", icon: Inbox },
  { href: "/pipeline", label: "Pipeline", icon: Hexagon },
  { href: "/sales", label: "Sales", icon: Handshake },
  { href: "/workflows", label: "Workflows", icon: Workflow },
  { href: "/dispatch", label: "Dispatch", icon: CalendarRange },
  { href: "/invoices", label: "Invoices", icon: Receipt },
  { href: "/reviews", label: "Reviews", icon: Star },
  { href: "/onboarding", label: "Onboarding", icon: Sparkles },
  { href: "/settings", label: "Settings", icon: Settings },
];

export const ALL_NAV: NavItem[] = [...DESK_NAV, ...WORK_NAV];

export function isActive(pathname: string, href: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}
