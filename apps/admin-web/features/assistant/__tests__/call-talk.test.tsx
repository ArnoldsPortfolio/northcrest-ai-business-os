// @vitest-environment happy-dom
import { act, renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { MockAssistantAdapter } from "../adapters/mock-assistant-adapter";
import { useAssistantThread } from "../hooks/use-assistant-thread";

describe("talking on a call", () => {
  it("keeps a second thing you say while the first is being answered, and sends it after", async () => {
    const port = new MockAssistantAdapter();
    const { result } = renderHook(() => useAssistantThread(port, true));
    await waitFor(() => expect(result.current.loading).toBe(false));
    await act(async () => {
      const first = result.current.sendVoice("first thing I said");
      await Promise.resolve();
      await result.current.sendVoice("second thing I said");
      await first;
    });
    await waitFor(() => {
      const said = (result.current.detail?.messages ?? []).filter((message) => message.role === "owner").map((message) => message.body);
      expect(said.slice(-2)).toEqual(["first thing I said", "second thing I said"]);
    });
  });
});
