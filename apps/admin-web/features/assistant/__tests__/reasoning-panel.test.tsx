/** @vitest-environment happy-dom */

import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { MessageItem } from "../chat/MessageItem";

describe("reasoning panel", () => {
  it("keeps the faint steps on the right after the reply finishes", () => {
    const { container } = render(
      <MessageItem
        message={{ id: "m1", role: "assistant", modality: "text", body: "Inbox is clear.", model: null }}
        isLastAnswer
        busy={false}
        onAskAgain={() => undefined}
        onRetry={() => undefined}
        tools={[{ id: "t1", label: "Checking jobs", state: "done" }]}
        onEdit={() => undefined}
      />,
    );
    const panel = container.querySelector("[aria-label='Agent reasoning']");
    expect(panel).toBeTruthy();
    expect(panel?.className).toContain("sm:w-44");
    expect(screen.getByText("Steps")).toBeTruthy();
    expect(container.querySelector("[data-side='right']")).toBeTruthy();
  });
});
