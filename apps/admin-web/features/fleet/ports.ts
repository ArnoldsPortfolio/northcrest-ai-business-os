import type { FleetUpdate } from "./types";

export interface FleetFeedPort {
  getUpdates(): Promise<FleetUpdate[]>;
}
