import { describe, expect, it } from "vitest";
import { CONSENT_WORDS, OUTCOME_WORDS, delayWords } from "./types";

describe("intake words", () => {
  it("says delays in plain words", () => {
    expect(delayWords(0)).toBe("right away");
    expect(delayWords(60)).toBe("1 hour later");
    expect(delayWords(1440)).toBe("1 day later");
    expect(delayWords(2880)).toBe("2 days later");
    expect(delayWords(45)).toBe("45 minutes later");
  });
  it("labels every outcome and consent state", () => {
    expect(OUTCOME_WORDS.rejected).toBe("Not added");
    expect(CONSENT_WORDS.stopped).toBe("Asked us to stop");
  });
});
