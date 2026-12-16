import { spokenText } from "./message-table";
import type { ReplyPlayback } from "./voice/types";

/** Unlocks audio on the send click, before the reply request. */
export function beginSpokenTurn(playback?: ReplyPlayback) {
  playback?.onSendStart();
}

/** Speaks the assistant reply as soon as it arrives. */
export function speakReply(playback: ReplyPlayback | undefined, body: string | null | undefined) {
  if (!playback || typeof body !== "string" || !body.trim()) return;
  playback.onReply(spokenText(body));
}
