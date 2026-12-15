import type { GlanceFigures } from "./glance";

export type GlanceAccess = { money: boolean; leads: boolean };

export interface GlancePort {
  load(access: GlanceAccess): Promise<GlanceFigures>;
}
