"use client";

import { ApiFleetAdapter } from "@/features/fleet/adapters/api-fleet-adapter";
import { MockFleetAdapter } from "@/features/fleet/adapters/mock-fleet-adapter";
import type { FleetFeedPort } from "@/features/fleet/ports";
import { ApiFlowAdapter } from "@/features/flow/adapters/api-flow-adapter";
import { MockFlowAdapter } from "@/features/flow/adapters/mock-flow-adapter";
import type { FlowGraphPort } from "@/features/flow/ports";
import { ApiMetricsAdapter } from "@/features/metrics/adapters/api-metrics-adapter";
import { MockMetricsAdapter } from "@/features/metrics/adapters/mock-metrics-adapter";
import type { MetricsPort } from "@/features/metrics/ports";
import { ApiSessionAdapter } from "@/features/session/adapters/api-session-adapter";
import { MockSessionAdapter } from "@/features/session/adapters/mock-session-adapter";
import type { SessionPort } from "@/features/session/ports";
import { DashboardSource } from "@/features/shared/dashboard-source";
import { createContext, useContext, useMemo } from "react";

export type Ports = { session: SessionPort; metrics: MetricsPort; fleet: FleetFeedPort; flow: FlowGraphPort; mock: boolean };

/** NEXT_PUBLIC_DESK_ADAPTER=mock serves seeded fictional data with no API. Anything else talks to the API. */
export function createPorts(mode: string | undefined): Ports {
  if (mode === "mock") {
    return {
      session: new MockSessionAdapter(),
      metrics: new MockMetricsAdapter(),
      fleet: new MockFleetAdapter(),
      flow: new MockFlowAdapter(),
      mock: true,
    };
  }
  const source = new DashboardSource();
  return {
    session: new ApiSessionAdapter(),
    metrics: new ApiMetricsAdapter(source),
    fleet: new ApiFleetAdapter(source),
    flow: new ApiFlowAdapter(source),
    mock: false,
  };
}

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
