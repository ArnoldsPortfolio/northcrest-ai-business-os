"use client";

import { useSession } from "@/features/shell/session-context";
import { usePorts } from "@/lib/ports";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

/** Owners who have not finished or skipped setup land on the welcome. Everyone else keeps the desk. */
export function FirstRunGate({ children }: { children: React.ReactNode }) {
  const { session } = useSession();
  const port = usePorts().onboarding;
  const pathname = usePathname();
  const router = useRouter();
  const owner = session.role === "owner";
  const [open, setOpen] = useState(!owner);

  useEffect(() => {
    if (!owner) {
      setOpen(true);
      return;
    }
    let cancelled = false;
    port
      .read()
      .then((state) => {
        if (cancelled) return;
        if (state.status === "needed" && pathname !== "/onboarding") {
          router.replace("/onboarding");
          return;
        }
        setOpen(true);
      })
      .catch(() => {
        if (!cancelled) setOpen(true);
      });
    return () => {
      cancelled = true;
    };
  }, [owner, pathname, port, router]);

  if (open) return <>{children}</>;
  return (
    <div className="fixed inset-0 z-[60] grid place-items-center bg-paper px-6 text-ink">
      <p className="display text-2xl">One moment.</p>
    </div>
  );
}
