import { mapActivity } from "@/features/shared/dashboard-mappers";
import type { DashboardSource } from "@/features/shared/dashboard-source";
import type { FleetFeedPort } from "../ports";
import type { FleetUpdate } from "../types";

export class ApiFleetAdapter implements FleetFeedPort {
  constructor(private readonly source: DashboardSource) {}

  async getUpdates(): Promise<FleetUpdate[]> {
    const data = await this.source.load();
    return data.activity.map(mapActivity);
  }
}
