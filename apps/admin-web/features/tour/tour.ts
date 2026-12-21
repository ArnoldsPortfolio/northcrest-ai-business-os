/** The guided tour: a short walk through the desk, with only the places this role can open. */

export type TourStep = { id: string; title: string; text: string; href: string; cta: string };

const ALL: Array<TourStep & { roles?: string[] }> = [
  {
    id: "assistant",
    title: "Talk to your assistant",
    text: "Tap the mic or type. Say things like: add a contact, book a meeting tomorrow at 1, add a task, email me my week. It can do several in one go.",
    href: "/",
    cta: "Open Home",
  },
  {
    id: "sales",
    title: "Leads and companies",
    text: "New leads land here, with where they came from. Drag them through your pipeline.",
    href: "/sales",
    cta: "Open Sales",
    roles: ["owner", "dispatcher", "admin", "platform_admin"],
  },
  {
    id: "customers",
    title: "Your customers",
    text: "People who bought, with jobs, invoices and what they still owe.",
    href: "/customers",
    cta: "Open Customers",
    roles: ["owner", "dispatcher", "platform_admin"],
  },
  {
    id: "calendar",
    title: "Calendar and jobs",
    text: "Meetings, appointments and tasks in one place. What you book by voice shows up here.",
    href: "/dispatch",
    cta: "Open Calendar",
  },
  {
    id: "invoices",
    title: "Invoices and payments",
    text: "Send an invoice with a pay link. Card payments come back on their own.",
    href: "/invoices",
    cta: "Open Invoices",
    roles: ["owner", "dispatcher", "platform_admin"],
  },
  {
    id: "marketing",
    title: "Forms and email",
    text: "Put a form on your website so visitors become leads, then email people who said yes.",
    href: "/marketing",
    cta: "Open Marketing",
    roles: ["owner"],
  },
  {
    id: "phone",
    title: "Phone receptionist",
    text: "Turn on the receptionist so missed calls turn into leads. Urgent calls ring you.",
    href: "/settings/phone-sms",
    cta: "Open phone settings",
    roles: ["owner"],
  },
  {
    id: "setup",
    title: "Finish setup",
    text: "The checklist shows which services are connected and what is left.",
    href: "/onboarding",
    cta: "Open the checklist",
    roles: ["owner", "platform_admin"],
  },
];

export function tourSteps(role: string): TourStep[] {
  return ALL.filter((step) => !step.roles || step.roles.includes(role)).map(({ roles: _roles, ...step }) => step);
}

export const TOUR_KEY = "northcrest-tour-seen";

export function clampStep(index: number, total: number): number {
  if (total <= 0) return 0;
  return Math.max(0, Math.min(total - 1, index));
}
