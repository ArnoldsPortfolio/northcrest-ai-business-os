import { defaultPersonality } from "./defaults";
import type { AgentHubPort } from "./ports";
import type { Personality, PersonalityChoice, TonePreset } from "./types";

export class MockAgentHubAdapter implements AgentHubPort {
  private readonly saved = new Map<string, Personality>();

  async personality(agentKey: string): Promise<Personality> {
    return this.saved.get(agentKey) ?? defaultPersonality(agentKey);
  }

  async savePersonality(agentKey: string, choice: PersonalityChoice): Promise<Personality> {
    const current = await this.personality(agentKey);
    const next = "preset" in choice ? applyPreset(current, choice.preset) : { ...current, roleSummary: choice.roleSummary.trim() };
    this.saved.set(agentKey, next);
    return next;
  }

  async recentRuns() {
    return [
      {
        id: "mock-run-1",
        name: "Lead capture",
        status: "succeeded",
        at: new Date().toISOString(),
      },
    ];
  }
}

function applyPreset(profile: Personality, preset: TonePreset): Personality {
  if (preset === "warmer") return { ...profile, energy: clamp(profile.energy + 1) };
  if (preset === "more_formal") return { ...profile, formality: clamp(profile.formality + 1) };
  return { ...profile, formality: clamp(profile.formality - 1) };
}

function clamp(value: number): number {
  return Math.max(1, Math.min(5, value));
}
