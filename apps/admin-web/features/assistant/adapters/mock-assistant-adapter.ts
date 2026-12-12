import type { AssistantPort } from "../ports";
import type { AssistantMessage, AssistantStatus, Suggestion, ThreadDetail, ThreadSummary, TurnResult } from "../types";

const QUOTE: Suggestion = {
  id: "sug-water-heater",
  title: "Review quote waiting for approval",
  reason: "Water heater replacement is waiting. The total on the quote is 6800.00.",
  actionKind: "open_quote_review",
  gateKind: "human_interrupt",
  moneyImpactAmount: "6800.00",
  status: "proposed",
  dedupeKey: "quote_needs_review:quote-water-heater",
};

const INVOICE: Suggestion = {
  id: "sug-invoice",
  title: "Follow up on an unpaid invoice",
  reason: "An invoice still has a balance of 420.00.",
  actionKind: "follow_up_invoice",
  gateKind: "human_interrupt",
  moneyImpactAmount: "420.00",
  status: "proposed",
  dedupeKey: "invoice_unpaid:invoice-420",
};

const SEEDED_MESSAGES: AssistantMessage[] = [
  {
    id: "msg-owner-1",
    role: "owner",
    modality: "text",
    body: "What should I look at today?",
    model: null,
  },
  {
    id: "msg-assistant-1",
    role: "assistant",
    modality: "text",
    body: "Open leads: 2. Quotes waiting for review: 1. Open jobs: 1. Open escalations: 1. The largest quote waiting is Water heater replacement at 6800.00.",
    model: "mock",
  },
];

/** Seeded Summit Peak desk. No network, no API key. */
export class MockAssistantAdapter implements AssistantPort {
  private messages = SEEDED_MESSAGES.map((message) => ({ ...message }));
  private suggestions = [QUOTE, INVOICE];
  private seq = 1;

  async status(): Promise<AssistantStatus> {
    return {
      mode: "mock",
      model: "gpt-6-luna",
      voiceMode: "push_to_talk",
      openSuggestionCount: this.suggestions.length,
      assistantName: "Personal Assistant Agent",
    };
  }

  async listThreads(): Promise<ThreadSummary[]> {
    return [{ id: "thread-summit", title: "What should I look at today?", channel: "text", updatedAt: "2026-12-12T15:00:00.000Z" }];
  }

  async createThread(): Promise<ThreadSummary> {
    return { id: "thread-summit", title: "", channel: "text", updatedAt: "2026-12-12T15:00:00.000Z" };
  }

  async getThread(): Promise<ThreadDetail> {
    const threads = await this.listThreads();
    return { thread: threads[0], messages: this.messages.map((message) => ({ ...message })) };
  }

  async listSuggestions(): Promise<Suggestion[]> {
    return this.suggestions.map((item) => ({ ...item }));
  }

  async sendMessage(_threadId: string, text: string): Promise<TurnResult> {
    this.seq += 1;
    const reply: AssistantMessage = {
      id: `msg-assistant-${this.seq}`,
      role: "assistant",
      modality: "text",
      body: "Open leads: 2. Quotes waiting for review: 1. The largest quote waiting is Water heater replacement at 6800.00.",
      model: "mock",
    };
    this.messages = [...this.messages, { id: `msg-owner-${this.seq}`, role: "owner", modality: "text", body: text, model: null }, reply];
    return { reply, suggestions: await this.listSuggestions(), memoriesProposed: [], mode: "mock" };
  }
}
