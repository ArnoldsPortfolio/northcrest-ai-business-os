/** The line under the mic strip during a call: how sending works, and why Hailey is not the voice you hear. */

export const CALL_HINT = "Take your time. Your words stay in the message box until you press Send.";

export function callNote(mode: "off" | "dictate" | "call", engine: "browser" | "elevenlabs" | null, problem: string): string | undefined {
  if (mode === "off") return undefined;
  if (mode === "dictate") return "Your words go into the message box. Press Send when you are ready.";
  if (engine === "browser") {
    const why = problem.trim() || "Hailey's voice did not come through.";
    return `${CALL_HINT} You are hearing the browser voice. ${why}`;
  }
  return CALL_HINT;
}
