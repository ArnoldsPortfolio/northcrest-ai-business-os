import type { Personality, PersonalityChoice, RunNote } from "./types";

export interface AgentHubPort {
  personality(agentKey: string): Promise<Personality>;
  savePersonality(agentKey: string, choice: PersonalityChoice): Promise<Personality>;
  recentRuns(): Promise<RunNote[]>;
}
