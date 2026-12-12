"use client";

import { api } from "@/lib/api";
import { CalendarRange, Hexagon, Inbox, LayoutDashboard, Receipt, Settings, Sparkles, Star, Users, Workflow } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

const links = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/inbox", label: "Inbox", icon: Inbox },
  { href: "/pipeline", label: "Pipeline", icon: Hexagon },
  { href: "/dispatch", label: "Dispatch", icon: CalendarRange },
  { href: "/invoices", label: "Invoices", icon: Receipt },
  { href: "/reviews", label: "Reviews", icon: Star },
  { href: "/agents", label: "Agents", icon: Users },
  { href: "/studio", label: "Flow Studio", icon: Workflow },
  { href: "/onboarding", label: "Onboarding", icon: Sparkles },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function Shell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [name, setName] = useState("Desk");
  const [dark, setDark] = useState(false);

  useEffect(() => {
    api<{ full_name: string }>("/v1/me")
      .then((me) => setName(me.full_name))
      .catch(() => router.replace("/login"));
    setDark(document.documentElement.classList.contains("dark"));
  }, [router]);

  function toggleTheme() {
    document.documentElement.classList.toggle("dark");
    setDark(document.documentElement.classList.contains("dark"));
  }

  return (
    <div className="min-h-screen md:grid md:grid-cols-[240px_1fr]">
      <aside className="border-b border-line bg-[var(--card)] md:min-h-screen md:border-b-0 md:border-r">
        <div className="px-5 py-6">
          <p className="display text-2xl">North Crest</p>
          <p className="text-sm opacity-70">Summit Peak desk</p>
        </div>
        <nav className="flex gap-1 overflow-x-auto px-3 pb-4 md:block md:space-y-1">
          {links.map((link) => {
            const Icon = link.icon;
            const active = pathname === link.href;
            return (
              <Link
                key={link.href}
                href={link.href}
                className={`flex items-center gap-2 rounded-full px-3 py-2 text-sm ${active ? "bg-copper text-white" : "hover:bg-black/5"}`}
              >
                <Icon size={16} />
                {link.label}
              </Link>
            );
          })}
        </nav>
      </aside>
      <div>
        <header className="flex items-center justify-between border-b border-line px-6 py-4">
          <p className="text-sm opacity-70">{name}</p>
          <button type="button" className="rounded-full border border-line px-3 py-1 text-sm" onClick={toggleTheme}>
            {dark ? "Light" : "Dark"}
          </button>
        </header>
        <main className="p-6">{children}</main>
      </div>
    </div>
  );
}
