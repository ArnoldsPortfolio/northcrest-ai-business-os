import { describe, expect, it } from "vitest";
import { SAMPLE_FIXES, SAMPLE_SUGGESTIONS, decideFix, decideSuggestion } from "./proposals";
import { advance, appendLine, beginTalk, canTalk, hangUp, refusedVoicePhase } from "./voice-session";

describe("voice session", () => {
  it("lets every desk role start", () => {
    expect(canTalk("owner")).toBe(true);
    expect(canTalk("dispatcher")).toBe(true);
    expect(canTalk("admin")).toBe(true);
    expect(beginTalk("technician", false)).toBe("listening");
    expect(beginTalk("platform_admin", false)).toBe("listening");
    expect(beginTalk("guest", false)).toBe("idle");
  });

  it("moves through listening, thinking, and speaking, then hangs up", () => {
    expect(beginTalk("owner", false)).toBe("listening");
    expect(advance("listening")).toBe("thinking");
    expect(advance("thinking")).toBe("speaking");
    expect(hangUp("speaking")).toBe("ended");
  });

  it("stops at the cap before listening", () => {
    expect(beginTalk("dispatcher", true)).toBe("capped");
    expect(hangUp("capped")).toBe("capped");
    expect(refusedVoicePhase(429, "You've reached this tier's voice minutes.")).toBe("capped");
    expect(refusedVoicePhase(200, "Voice isn't available right now")).toBe("idle");
  });

  it("keeps a transcript and applies or dismisses a proposal", () => {
    const lines = appendLine([], { role: "assistant", text: "I'm here. What do you need?" });
    expect(lines).toHaveLength(1);
    expect(decideSuggestion(SAMPLE_SUGGESTIONS, "sug-1", "applied")[0].status).toBe("applied");
    expect(decideFix(SAMPLE_FIXES, "fix-1", "dismissed")[0].status).toBe("dismissed");
    expect(decideFix(SAMPLE_FIXES, "missing", "applied")[0].status).toBe("open");
  });
});
