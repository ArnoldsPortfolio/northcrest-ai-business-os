import { describe, expect, it } from "vitest";
import { type ModelUsage, tokenText, usageLine } from "../view";

const base: ModelUsage = {
  days: 7,
  turns: 0,
  model_calls: 0,
  prompt_tokens: 0,
  completion_tokens: 0,
  per_turn: { model_calls: null, prompt_tokens: null, completion_tokens: null },
  by_kind: [],
};

describe("model usage text", () => {
  it("says so when there is nothing yet", () => {
    expect(usageLine(base)).toBe("No chat turns in the last 7 days.");
    expect(tokenText(null)).toBe("no data yet");
  });
  it("words measured averages", () => {
    const line = usageLine({ ...base, turns: 12, per_turn: { model_calls: 2.5, prompt_tokens: 4200, completion_tokens: 310 } });
    expect(line).toBe("12 chat turns. Each used about 4,200 tokens in and 310 out, across 2.5 model calls.");
  });
});
