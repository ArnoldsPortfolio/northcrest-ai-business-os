/** Time-of-day greeting. The accent line is the approved home copy. */

export function dayPart(now: Date): "morning" | "afternoon" | "evening" {
  const hour = now.getHours();
  if (hour < 12) return "morning";
  if (hour < 17) return "afternoon";
  return "evening";
}

export function firstName(fullName: string): string {
  const name = fullName.trim().split(/\s+/)[0];
  return name || "there";
}

export function greetingLine(fullName: string, now: Date): string {
  return `Good ${dayPart(now)}, ${firstName(fullName)}`;
}
