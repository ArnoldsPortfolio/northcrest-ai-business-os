"use client";

import { type Ports, createPorts } from "@/lib/create-ports";
import { createContext, useContext, useMemo } from "react";

const PortsContext = createContext<Ports | null>(null);

export function PortsProvider({ children }: { children: React.ReactNode }) {
  const ports = useMemo(() => createPorts(process.env.NEXT_PUBLIC_DESK_ADAPTER), []);
  return <PortsContext.Provider value={ports}>{children}</PortsContext.Provider>;
}

export function usePorts(): Ports {
  const ports = useContext(PortsContext);
  if (!ports) throw new Error("usePorts must be used inside PortsProvider");
  return ports;
}

export type { Ports };
