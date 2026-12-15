export type OutboundDraft = { channel: "sms" | "email" | "voice"; body: string };

/** The Draft: sentence in a reply is a proposal. It is not a send. */
export function draftFromReply(body: string): OutboundDraft | null {
  const marker = "Draft:";
  const at = body.indexOf(marker);
  if (at < 0) return null;
  let sentence = body.slice(at + marker.length).trim();
  const stop = sentence.indexOf("Nothing is sent");
  if (stop >= 0) sentence = sentence.slice(0, stop).trim();
  if (!sentence) return null;
  return { channel: "sms", body: sentence };
}
