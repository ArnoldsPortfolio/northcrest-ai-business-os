import type { FeatureFlags } from "@/features/session/types";
import {
  Activity,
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
  { href: "/observability", label: "Observability", icon: Activity },
  { href: "/dispatch", label: "Calendar", icon: CalendarRange },
  { href: "/invoices", label: "Finance", icon: Receipt },
  { href: "/onboarding", label: "Onboarding", icon: Sparkles },
  { href: "/feedback", label: "Feedback", icon: MessageSquarePlus },
  { href: "/settings", label: "Settings", icon: Settings },
];

/** Sits at the very bottom of the Agents list, not in the work menu. */
export const AGENT_APPROVALS: NavItem = { href: "/approvals", label: "Agent approvals", icon: ShieldCheck };

/** Pages most owners open rarely. The sidebar folds them under More so the main list stays short. */
export const MORE_HREFS = ["/onboarding", "/feedback", "/applications", "/quotas", "/observability"];

export const ALL_NAV: NavItem[] = [...DESK_NAV, ...WORK_NAV, AGENT_APPROVALS];

const HREF_FEATURE: Record<string, keyof FeatureFlags> = {
  "/": "assistant",
  "/dashboard": "command_center",
  "/agents": "agents",
  "/teammates": "teammates",
  "/mail": "email",
  "/sales": "sales",
  "/customers": "customers",
  "/marketing": "marketing",
  "/dispatch": "calendar",
  "/invoices": "finance",
  "/feedback": "feedback",
  "/approvals": "agents",
};

export function navForRole(role: string, features?: FeatureFlags): { desk: NavItem[]; work: NavItem[] } {
  const hideMoney = role === "admin" || role === "technician";
  const hidden = new Set<string>([
    ...(hideMoney ? ["/invoices"] : []),
    ...(["owner", "dispatcher", "platform_admin"].includes(role) ? [] : ["/marketing"]),
    ...(role === "platform_admin" ? [] : ["/applications", "/quotas", "/observability"]),
  ]);
  const desk = DESK_NAV.filter((item) => allowedByPlan(item.href, features));
  const work = WORK_NAV.filter((item) => !hidden.has(item.href) && allowedByPlan(item.href, features));
  return { desk, work };
}

export function allowedByPlan(href: string, features?: FeatureFlags): boolean {
  if (!features) return true;
  const key = HREF_FEATURE[href];
  if (!key) return true;
  return features[key] !== false;
}

export function featureForPage(pathname: string): keyof FeatureFlags | null {
  if (pathname === "/") return "assistant";
  const match = Object.keys(HREF_FEATURE)
    .filter((href) => href !== "/")
    .sort((a, b) => b.length - a.length)
    .find((href) => pathname === href || pathname.startsWith(`${href}/`));
  if (match) return HREF_FEATURE[match];
  if (pathname === "/import" || pathname.startsWith("/import/")) return "customers";
  if (pathname === "/inbox" || pathname.startsWith("/inbox/")) return "email";
  if (pathname === "/vendors" || pathname.startsWith("/vendors/")) return "finance";
  if (pathname === "/assistant" || pathname.startsWith("/assistant/")) return "assistant";
  return null;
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

export function mobileNavItems(role: string, features?: FeatureFlags): NavItem[] {
  const nav = navForRole(role, features);
  const allowed = [...nav.desk, ...nav.work];
  return MOBILE_HREFS.map((href) => allowed.find((item) => item.href === href)).filter((item): item is NavItem => Boolean(item));
}
