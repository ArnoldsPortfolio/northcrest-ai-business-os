/** True only for a binary Yes/No confirmation. Open-ended and A-or-B questions never qualify. */
export function asksConfirm(body: string): boolean {
  const text = body || "";
  if (/\byes or no\b/i.test(text)) return true;
  if (/\bor\b.+\?/i.test(text)) return false;
  if (/\b(who|what|which|where|when|how)\b.+\?/i.test(text)) return false;
  return (
    /\bconfirm to proceed\b/i.test(text) ||
    /\b(shall i|should i|do you want me to|ready for me to)\b/i.test(text) ||
    /\bsave it now\?/i.test(text) ||
    /\bcreate\b.{0,80}\binvoice\b.+\?/i.test(text) ||
    (/\bconfirm\b/i.test(text) && text.includes("?"))
  );
}
