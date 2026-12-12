import type { ActivityStatus } from "@/features/shared/activity";
import type { Sector } from "@/features/shared/sectors";

export type FleetUpdate = {
  id: string;
  sector: Sector;
  actorKind: "agent" | "engineer";
  actorName: string;
  summary: string;
  status: ActivityStatus;
  createdAt: string;
};
