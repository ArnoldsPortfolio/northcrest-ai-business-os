import assert from "node:assert/strict";
import test from "node:test";

import { MockStt, MockTts, speechPorts } from "./speech.js";

test("no key uses mock speech", () => {
  const ports = speechPorts("");
  assert.ok(ports.stt instanceof MockStt);
  assert.ok(ports.tts instanceof MockTts);
  assert.equal(ports.stt.transcribe(Buffer.from("a")).mocked, true);
  assert.equal(ports.tts.speak("hello").mocked, true);
});
