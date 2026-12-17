/** Enter sends. Shift+Enter makes a new line. A key press inside an IME composition never sends. */
export function shouldSubmit(event: {
  key: string;
  shiftKey: boolean;
  isComposing?: boolean;
  nativeEvent?: { isComposing?: boolean };
}): boolean {
  const composing = event.isComposing || event.nativeEvent?.isComposing;
  return event.key === "Enter" && !event.shiftKey && !composing;
}

/** The height a textarea should take for its text, capped so a long message scrolls instead of growing forever. */
export function fitHeight(scrollHeight: number, max = 168): number {
  return Math.min(scrollHeight, max);
}
