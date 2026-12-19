import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CALL_PAUSE_MS, UtteranceBuffer } from "../listen/utterance-buffer";

describe("UtteranceBuffer", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("waits for a real pause before sending", () => {
    const sent: string[] = [];
    const buffer = new UtteranceBuffer((text) => sent.push(text));
    buffer.add("add a lead");
    vi.advanceTimersByTime(CALL_PAUSE_MS - 1);
    expect(sent).toEqual([]);
    vi.advanceTimersByTime(1);
    expect(sent).toEqual(["add a lead"]);
  });

  it("joins sentences spoken with breaths in between into one message", () => {
    const sent: string[] = [];
    const buffer = new UtteranceBuffer((text) => sent.push(text));
    buffer.add("add a lead called Dana");
    vi.advanceTimersByTime(1500);
    buffer.add("her number is 555 0142");
    vi.advanceTimersByTime(1500);
    expect(sent).toEqual([]);
    vi.advanceTimersByTime(CALL_PAUSE_MS);
    expect(sent).toEqual(["add a lead called Dana her number is 555 0142"]);
  });

  it("sends on flush, drops on cancel, ignores blanks", () => {
    const sent: string[] = [];
    const buffer = new UtteranceBuffer((text) => sent.push(text));
    buffer.add("   ");
    expect(buffer.pending()).toBe(false);
    buffer.add("hello");
    buffer.flush();
    buffer.add("never mind");
    buffer.cancel();
    vi.advanceTimersByTime(CALL_PAUSE_MS * 2);
    expect(sent).toEqual(["hello"]);
  });
});
