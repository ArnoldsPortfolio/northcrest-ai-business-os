import { api } from "@/lib/api";
import type { ListenPreferencePort } from "./ports";

type ListenDto = { auto_activate: boolean };

export class ApiListenPreferenceAdapter implements ListenPreferencePort {
  constructor(private readonly request: <T>(path: string, init?: RequestInit) => Promise<T> = api) {}

  async read(): Promise<boolean> {
    const body = await this.request<ListenDto>("v1/assistant/listen");
    return body.auto_activate;
  }

  async save(autoActivate: boolean): Promise<boolean> {
    const body = await this.request<ListenDto>("v1/assistant/listen", {
      method: "PUT",
      body: JSON.stringify({ auto_activate: autoActivate }),
    });
    return body.auto_activate;
  }
}
