import { ConfirmDialog } from "@/features/agents-desk/ConfirmDialog";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { beginSpokenTurn, speakReply } from "../chat-voice";
import { ChatColumn } from "../components/ChatColumn";
import { SuggestionChips } from "../components/SuggestionChips";
import { SuggestionTiles, tilesFromPrompts, tilesFromSuggestions } from "../components/SuggestionTiles";
import { choiceText, clickableSuggestions } from "../suggestion-choice";
import type { Suggestion } from "../types";

const quote: Suggestion = {
  id: "sug-1",
  title: "Review quote waiting for approval",
  reason: "Water heater replacement is waiting.",
  actionKind: "open_quote_review",
  gateKind: "human_interrupt",
  moneyImpactAmount: "6800.00",
  status: "proposed",
  dedupeKey: "quote_needs_review:q1",
  prompt: "Review quote waiting for approval",
};

describe("suggestion chips", () => {
  it("uses the structured prompt and skips a clear desk", () => {
    expect(choiceText(quote)).toBe("Review quote waiting for approval");
    expect(choiceText({ prompt: "  ", actionKind: "open_quote_review" })).toBeNull();
    expect(choiceText({ prompt: "Nothing needs you right now", actionKind: "show_clear" })).toBeNull();
    expect(clickableSuggestions([quote])).toHaveLength(1);
    const html = renderToStaticMarkup(createElement(SuggestionChips, { suggestions: [quote], disabled: false, onChoose: () => undefined }));
    expect(html).toContain("Review quote waiting for approval");
    expect(html).toContain('aria-label="Suggestions"');
  });
});

describe("agent chat voice", () => {
  it("unlocks speech on send and speaks the reply body", () => {
    const events: string[] = [];
    const playback = {
      onSendStart() {
        events.push("prime");
      },
      onReply(text: string) {
        events.push(text);
      },
    };
    beginSpokenTurn(playback);
    speakReply(playback, "Open leads: 2.");
    speakReply(playback, "  ");
    expect(events).toEqual(["prime", "Open leads: 2."]);
  });

  it("shows the speaker control and the delete control in the chat view", () => {
    const html = renderToStaticMarkup(
      createElement(ChatColumn, {
        detail: { thread: { id: "t1", title: "Today", channel: "text", updatedAt: null }, messages: [] },
        status: null,
        suggestions: [quote],
        error: "",
        loading: false,
        sending: false,
        draft: "",
        onDraft: () => undefined,
        onSend: () => undefined,
        onChoose: () => undefined,
        onDeleteChat: () => undefined,
        showSteps: true,
        heading: true,
        title: "Personal Assistant Agent",
        speaker: { enabled: true, onToggle: () => undefined },
      }),
    );
    expect(html).toContain('aria-label="Mute spoken replies"');
    expect(html).toContain('aria-label="Delete this chat"');
    expect(html).toContain("Review quote waiting for approval");
  });
});

describe("delete confirmation", () => {
  it("asks before deleting the chat and its messages", () => {
    const html = renderToStaticMarkup(
      createElement(ConfirmDialog, {
        open: true,
        title: "Delete this chat?",
        body: "Delete Today and its messages. This cannot be undone.",
        confirmLabel: "Delete chat",
        onConfirm: () => undefined,
        onCancel: () => undefined,
      }),
    );
    expect(html).toContain("Delete this chat?");
    expect(html).toContain("its messages");
    expect(html).toContain("Delete chat");
    expect(html).toContain("Cancel");
  });
});

describe("suggestion tiles", () => {
  it("makes one large tile per real suggestion and skips a clear desk", () => {
    const tiles = tilesFromSuggestions([quote, { ...quote, id: "sug-2", actionKind: "show_clear" }]);
    expect(tiles).toEqual([
      {
        id: "sug-1",
        title: "Review quote waiting for approval",
        detail: "Water heater replacement is waiting.",
        send: "Review quote waiting for approval",
      },
    ]);
    const html = renderToStaticMarkup(createElement(SuggestionTiles, { tiles, disabled: false, onChoose: () => undefined }));
    expect(html).toContain('aria-label="Suggestions"');
    expect(html).toContain("rounded-full");
    expect(html).toContain("flex-col gap-2");
    expect(html).not.toContain("aspect-square");
    expect(html).toContain("Water heater replacement is waiting.");
  });

  it("hides a suggestion once it has been started in this chat", () => {
    const started = "Review quote waiting for approval";
    expect(tilesFromSuggestions([quote], 3, [started])).toEqual([]);
    expect(tilesFromSuggestions([quote], 3, ["something else"])).toHaveLength(1);
  });

  it("turns starter prompts into tiles and renders nothing when empty", () => {
    expect(tilesFromPrompts(["What can you do?"])).toEqual([
      { id: "What can you do?", title: "What can you do?", send: "What can you do?", detail: "A next step you can tap to keep going." },
    ]);
    expect(renderToStaticMarkup(createElement(SuggestionTiles, { tiles: [], disabled: false, onChoose: () => undefined }))).toBe("");
  });
});
