import type { AssistantStatus, Suggestion, ThreadDetail, ThreadSummary, TurnResult } from "./types";

export interface AssistantPort {
  status(): Promise<AssistantStatus>;
  listThreads(): Promise<ThreadSummary[]>;
  createThread(channel: "text" | "voice"): Promise<ThreadSummary>;
  getThread(threadId: string): Promise<ThreadDetail>;
  listSuggestions(): Promise<Suggestion[]>;
  sendMessage(threadId: string, text: string, modality?: "text" | "voice"): Promise<TurnResult>;
}
