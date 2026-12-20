/** True when the assistant asked the owner to confirm before going on. */
export function asksConfirm(body: string): boolean {
  const text = body || "";
  return (
    /\bconfirm to proceed\b/i.test(text) ||
    /\b(shall i|should i|want me to|do you want me to|ready for me to)\b/i.test(text) ||
    /\byes or no\b/i.test(text) ||
    (/\bconfirm\b/i.test(text) && text.includes("?"))
  );
}
