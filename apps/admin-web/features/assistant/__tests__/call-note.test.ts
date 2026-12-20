import { describe, expect, it } from "vitest";
import { CALL_HINT, callNote } from "../listen/call-note";

describe("call note", () => {
  it("says nothing when the microphone is off", () => {
    expect(callNote("off", null, "")).toBeUndefined();
  });

  it("tells you nothing is sent until you press Send", () => {
    expect(callNote("call", "elevenlabs", "")).toBe(CALL_HINT);
    expect(callNote("call", null, "")).toContain("press Send");
    expect(callNote("dictate", null, "")).toContain("Send");
  });

  it("says why you hear the browser voice instead of Hailey", () => {
    const note = callNote("call", "browser", "Hailey's voice is not connected: ELEVENLABS_API_KEY is not set on the API service.") ?? "";
    expect(note).toContain("browser voice");
    expect(note).toContain("ELEVENLABS_API_KEY");
    expect(callNote("call", "browser", "")).toContain("did not come through");
  });
});
