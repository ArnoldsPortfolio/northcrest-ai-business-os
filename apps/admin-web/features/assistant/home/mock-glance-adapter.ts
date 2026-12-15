import type { GlancePort } from "./ports";

/** Fictional Summit Peak figures for the offline desk. */
export class MockGlanceAdapter implements GlancePort {
  async load(access: { money: boolean; leads: boolean }) {
    return {
      leadsToday: access.leads ? 2 : null,
      quotesOut: access.money ? 6800 : null,
      owed: access.money ? 1250 : null,
    };
  }
}
