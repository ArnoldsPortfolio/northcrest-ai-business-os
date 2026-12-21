import {
  Bot,
  CalendarRange,
  ClipboardList,
  Contact,
  Gauge,
  Handshake,
  LayoutDashboard,
  type LucideIcon,
  Mail,
  Megaphone,
  MessageSquare,
  MessageSquarePlus,
  Receipt,
  Settings,
  ShieldCheck,
  Sparkles,
  UsersRound,
} from "lucide-react";

export type NavItem = { href: string; label: string; icon: LucideIcon };

export const HOME_HREF = "/";

export const DESK_NAV: NavItem[] = [
  { href: HOME_HREF, label: "Home", icon: MessageSquare },
  { href: "/dashboard", label: "Command Center", icon: LayoutDashboard },
  { href: "/agents", label: "Agents", icon: Bot },
  { href: "/teammates", label: "Teammates", icon: UsersRound },
];

export const WORK_NAV: NavItem[] = [
  { href: "/mail", label: "Email", icon: Mail },
  { href: "/sales", label: "Sales", icon: Handshake },
  { href: "/customers", label: "Customers", icon: Contact },
  { href: "/marketing", label: "Marketing", icon: Megaphone },
  { href: "/applications", label: "Applications", icon: ClipboardList },
  { href: "/quotas", label: "Quotas", icon: Gauge },
  { href: "/dispatch", label: "Calendar", icon: CalendarRange },
  { href: "/invoices", label: "Finance", icon: Receipt },
  { href: "/onboarding", label: "Onboarding", icon: Sparkles },
  { href: "/feedback", label: "Feedback", icon: MessageSquarePlus },
  { href: "/settings", label: "Settings", icon: Settings },
];

/** Sits at the very bottom of the Agents list, not in the work menu. */
export const AGENT_APPROVALS: NavItem = { href: "/approvals", label: "Agent approvals", icon: ShieldCheck };

export const ALL_NAV: NavItem[] = [...DESK_NAV, ...WORK_NAV, AGENT_APPROVALS];

export function navForRole(role: string): { desk: NavItem[]; work: NavItem[] } {
  const hideMoney = role === "admin" || role === "technician";
  const hidden = new Set<string>([
    ...(hideMoney ? ["/invoices"] : []),
    ...(["owner", "dispatcher", "platform_admin"].includes(role) ? [] : ["/marketing"]),
    ...(role === "platform_admin" ? [] : ["/applications", "/quotas"]),
  ]);
  const work = WORK_NAV.filter((item) => !hidden.has(item.href));
  return { desk: DESK_NAV, work };
}

export function isActive(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(`${href}/`);
}

/** Home and an agent chat fill the phone. The icon rail stays off those screens. */
export function isFullBleed(pathname: string): boolean {
  if (pathname === HOME_HREF) return true;
  return /^\/agents\/[^/]+\/chat\/?$/.test(pathname);
}

/** The few places a thumb reaches most. Everything else sits behind More, which opens the full menu. */
const MOBILE_HREFS = [HOME_HREF, "/mail", "/sales", "/dispatch"];

export function mobileNavItems(role: string): NavItem[] {
  const allowed = [...DESK_NAV, ...navForRole(role).work];
  return MOBILE_HREFS.map((href) => allowed.find((item) => item.href === href)).filter((item): item is NavItem => Boolean(item));
}
