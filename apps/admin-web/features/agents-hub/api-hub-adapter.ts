import { api } from "@/lib/api";
import { defaultPersonality } from "./defaults";
import type { AgentHubPort } from "./ports";
import type { Personality, PersonalityChoice, RunNote } from "./types";

type RequestFn = <T>(path: string, init?: RequestInit) => Promise<T>;

type PersonalityDto = {
  name: string;
  role_summary: string;
  formality: number;
  verbosity: number;
  energy: number;
  greeting?: string;
};

type WorkflowList = { items: { id: string; name: string }[] };
type RunList = { items: { id: string; status: string; created_at: string }[] };

export class ApiAgentHubAdapter implements AgentHubPort {
  constructor(private readonly request: RequestFn = api) {}

  async personality(agentKey: string): Promise<Personality> {
    const body = await this.request<PersonalityDto>(`/v1/assistant/agents/${encodeURIComponent(agentKey)}/personality`);
    return mapPersonality(body, agentKey);
  }

  async savePersonality(agentKey: string, choice: PersonalityChoice): Promise<Personality> {
    const payload = "preset" in choice ? { preset: choice.preset } : { role_summary: choice.roleSummary };
    const body = await this.request<PersonalityDto>(`/v1/assistant/agents/${encodeURIComponent(agentKey)}/personality`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
    return mapPersonality(body, agentKey);
  }

  async recentRuns(): Promise<RunNote[]> {
    try {
      const list = await this.request<WorkflowList>("/v1/workflows?limit=4");
      const notes = await Promise.all(list.items.slice(0, 4).map((item) => this.latestRun(item.id, item.name)));
      return notes.filter((note): note is RunNote => note !== null);
    } catch {
      return [];
    }
  }

  private async latestRun(id: string, name: string): Promise<RunNote | null> {
    const runs = await this.request<RunList>(`/v1/workflows/${encodeURIComponent(id)}/runs?limit=1`);
    const run = runs.items[0];
    if (!run) return null;
    return { id: run.id, name, status: run.status, at: run.created_at };
  }
}

function mapPersonality(body: PersonalityDto, agentKey: string): Personality {
  const fallback = defaultPersonality(agentKey);
  return {
    name: body.name || fallback.name,
    roleSummary: body.role_summary,
    formality: body.formality,
    verbosity: body.verbosity,
    energy: body.energy,
    greeting: body.greeting || fallback.greeting,
  };
}
