import {
  Bot,
  CalendarRange,
  Hexagon,
  Inbox,
  Layers,
  LayoutDashboard,
  type LucideIcon,
  MessageCircle,
  Receipt,
  Settings,
  Sparkles,
  Star,
  UsersRound,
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
  { href: "/dispatch", label: "Dispatch", icon: CalendarRange },
  { href: "/invoices", label: "Invoices", icon: Receipt },
  { href: "/reviews", label: "Reviews", icon: Star },
  { href: "/onboarding", label: "Onboarding", icon: Sparkles },
  { href: "/settings", label: "Settings", icon: Settings },
  { href: "/assistant", label: "Personal Assistant Agent", icon: MessageCircle },
];

export const ALL_NAV: NavItem[] = [...DESK_NAV, ...WORK_NAV];

export function isActive(pathname: string, href: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}
