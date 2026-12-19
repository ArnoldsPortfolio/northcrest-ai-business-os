import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { MessageComposer } from "../chat/MessageComposer";
import { shouldSubmit } from "../chat/composer-keys";

const base = {
  draft: "hello",
  sending: false,
  phase: "off" as const,
  onDraft: () => undefined,
  onSend: () => undefined,
  onStop: () => undefined,
  onListen: () => undefined,
};

describe("message box buttons", () => {
  it("has a dictate mic and a voice conversation button, and no Send button", () => {
    const html = renderToStaticMarkup(<MessageComposer {...base} onDictate={() => undefined} mode="off" />);
    expect(html).toContain("Dictate a message");
    expect(html).toContain("Start voice conversation");
    expect(html).not.toContain('aria-label="Send"');
    expect(html).not.toContain('type="submit"');
  });

  it("shows only the voice conversation button where dictation is not offered", () => {
    const html = renderToStaticMarkup(<MessageComposer {...base} />);
    expect(html).not.toContain("Dictate a message");
    expect(html).toContain("Start voice conversation");
  });

  it("says which one is running", () => {
    const call = renderToStaticMarkup(
      <MessageComposer {...base} phase="listening" mode="call" onDictate={() => undefined} readBars={() => [0]} />,
    );
    expect(call).toContain("End voice conversation");
    const dictating = renderToStaticMarkup(
      <MessageComposer {...base} phase="listening" mode="dictate" onDictate={() => undefined} readBars={() => [0]} />,
    );
    expect(dictating).toContain("Stop dictating");
    expect(dictating).toContain("Start voice conversation");
  });

  it("Enter sends and Shift+Enter makes a new line", () => {
    expect(shouldSubmit({ key: "Enter", shiftKey: false })).toBe(true);
    expect(shouldSubmit({ key: "Enter", shiftKey: true })).toBe(false);
  });
});
