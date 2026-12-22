export const VOICE_UNAVAILABLE = "Voice isn't available right now — you can type instead.";

export type VoiceResult = {
  available: boolean;
  message: string;
  transcript: { role: "owner" | "assistant"; text: string }[];
  capped?: boolean;
};

export async function requestVoiceSession(threadId: string): Promise<VoiceResult> {
  if (!threadId || typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) {
    return { available: false, message: VOICE_UNAVAILABLE, transcript: [] };
  }
  let audio = "";
  try {
    audio = await recordClip();
  } catch {
    return { available: false, message: VOICE_UNAVAILABLE, transcript: [] };
  }
  const response = await fetch(`/api/backend/v1/assistant/threads/${threadId}/voice`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ audio_base64: audio }),
  });
  if (response.status === 429) {
    return { available: false, message: await capMessage(response), transcript: [], capped: true };
  }
  if (!response.ok) return { available: false, message: VOICE_UNAVAILABLE, transcript: [] };
  const body = (await response.json()) as VoiceResult;
  if (!body.available) return { available: false, message: body.message || VOICE_UNAVAILABLE, transcript: [] };
  return body;
}

async function capMessage(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string" && body.detail.trim()) return body.detail;
  } catch {
    /* The cap response was not JSON. */
  }
  return "You've reached this tier's voice minutes. Voice chat is paused until the next period.";
}

async function recordClip(): Promise<string> {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const recorder = new MediaRecorder(stream);
  const chunks: Blob[] = [];
  recorder.addEventListener("dataavailable", (event) => {
    if (event.data.size > 0) chunks.push(event.data);
  });
  const stopped = new Promise<void>((resolve) => recorder.addEventListener("stop", () => resolve()));
  recorder.start();
  await new Promise((resolve) => window.setTimeout(resolve, 1200));
  recorder.stop();
  await stopped;
  for (const track of stream.getTracks()) track.stop();
  const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
  const bytes = new Uint8Array(await blob.arrayBuffer());
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary);
}
