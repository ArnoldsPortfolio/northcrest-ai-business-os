export type GuideStep = {
  id: string;
  label: string;
  detail: string;
  state: "done" | "pending";
  href: string;
  action: string;
  internal: boolean;
};

export type SetupGuide = { steps: GuideStep[]; note: string };

export function stepStateLabel(state: string): "Done" | "Pending" {
  return state === "done" ? "Done" : "Pending";
}

/** A second filter. The API already omits internal checks for anyone who is not a platform admin. */
export function visibleGuide(steps: GuideStep[], role: string): GuideStep[] {
  if (role === "platform_admin") return steps;
  return steps.filter((step) => !step.internal);
}
