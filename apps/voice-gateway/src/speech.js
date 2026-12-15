/** Speech ports for the gateway. No key means mocks. This process is not deployed from here. */

export class MockStt {
  transcribe(_audio) {
    return { text: "mock transcript", mocked: true };
  }
}

export class MockTts {
  speak(text) {
    return { audio: Buffer.from(text), contentType: "audio/mpeg", mocked: true };
  }
}

export class ElevenLabsStt {
  constructor(apiKey) {
    this.apiKey = apiKey;
  }

  transcribe(_audio) {
    throw new Error("ElevenLabs speech-to-text is not called without a live key");
  }
}

export class ElevenLabsTts {
  constructor(apiKey) {
    this.apiKey = apiKey;
  }

  speak(_text) {
    throw new Error("ElevenLabs text-to-speech is not called without a live key");
  }
}

export function speechPorts(apiKey) {
  if (!apiKey || !String(apiKey).trim()) {
    return { stt: new MockStt(), tts: new MockTts() };
  }
  const key = String(apiKey).trim();
  return { stt: new ElevenLabsStt(key), tts: new ElevenLabsTts(key) };
}
