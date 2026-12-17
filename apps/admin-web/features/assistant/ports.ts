import type {
  AgentCatalogResponse,
  AgentProfile,
  AssistantStatus,
  ProposedAction,
  Suggestion,
  ThreadDetail,
  ThreadSummary,
  TurnResult,
} from "./types";

export interface AssistantPort {
  status(): Promise<AssistantStatus>;
  listThreads(agentKey?: string): Promise<ThreadSummary[]>;
  createThread(channel: "text" | "voice", agentKey?: string): Promise<ThreadSummary>;
  getThread(threadId: string): Promise<ThreadDetail>;
  renameThread(threadId: string, title: string): Promise<ThreadSummary>;
  deleteThread(threadId: string): Promise<void>;
  listSuggestions(): Promise<Suggestion[]>;
  sendMessage(threadId: string, text: string, modality?: "text" | "voice"): Promise<TurnResult>;
  streamMessage(
    threadId: string,
    text: string,
    onDelta: (delta: string) => void,
    modality?: "text" | "voice",
    signal?: AbortSignal,
  ): Promise<TurnResult>;
  confirmAction(actionId: string): Promise<ProposedAction>;
  cancelAction(actionId: string): Promise<ProposedAction>;
  agents(): Promise<AgentCatalogResponse>;
  saveDepartments(enabled: string[]): Promise<AgentCatalogResponse>;
  profile(agentKey: string): Promise<AgentProfile>;
}
