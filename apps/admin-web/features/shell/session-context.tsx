"use client";

import type { SessionInfo } from "@/features/session/types";
import { usePorts } from "@/lib/ports";
import { useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

type SessionValue = {
  session: SessionInfo;
  switchTenant: (tenantId: string) => Promise<void>;
  signOut: () => Promise<void>;
  refresh: () => Promise<void>;
};

const SessionContext = createContext<SessionValue | null>(null);

export function useSession(): SessionValue {
  const value = useContext(SessionContext);
  if (!value) throw new Error("useSession must be used inside SessionProvider");
  return value;
}

/**
 * Loads the session once. The tenant list and the active tenant come only from the server session port.
 * Children are keyed by the active tenant so every screen reloads its data after a switch.
 */
export function SessionProvider({ children, fallback }: { children: React.ReactNode; fallback: React.ReactNode }) {
  const { session: port, mock } = usePorts();
  const router = useRouter();
  const [session, setSession] = useState<SessionInfo | null>(null);

  useEffect(() => {
    port
      .getSession()
      .then(setSession)
      .catch(() => router.replace("/login"));
  }, [port, router]);

  const switchTenant = useCallback(
    async (tenantId: string) => {
      setSession(await port.selectTenant(tenantId));
    },
    [port],
  );

  const signOut = useCallback(async () => {
    await port.signOut().catch(() => undefined);
    router.replace(mock ? "/" : "/login");
  }, [port, router, mock]);

  const refresh = useCallback(async () => {
    try {
      setSession(await port.getSession());
    } catch {
      // Keep the session already on screen when a reload fails.
    }
  }, [port]);

  const value = useMemo(() => (session ? { session, switchTenant, signOut, refresh } : null), [session, switchTenant, signOut, refresh]);
  if (!value) return <>{fallback}</>;
  return (
    <SessionContext.Provider value={value}>
      <div key={value.session.activeTenantId} className="contents">
        {children}
      </div>
    </SessionContext.Provider>
  );
}
