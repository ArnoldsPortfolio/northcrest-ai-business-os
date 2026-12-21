export type NumberType = "local" | "toll_free";

export type OnboardingState = {
  number_type: NumberType | null;
  preferred_area_code: string;
  provisioned_phone_number: string;
  legal_business_name: string;
  ein_last4: string;
  business_address: string;
  website_url: string;
  contact_name: string;
  contact_email: string;
  contact_phone: string;
  opt_in_slug: string;
  hosted_policy_url: string;
  registration_status: string;
  registration_label: string;
  rejection_reason: string;
  live_provisioning: boolean;
  provisioner_live: boolean;
  webhooks: { sms_url: string; voice_url: string; status_url: string };
};

export type AvailableNumber = {
  phone_number: string;
  friendly_name: string;
  number_type: NumberType;
  region: string;
};

export type PolicyPage = {
  legal_business_name: string;
  business_address: string;
  website_url: string;
  contact_name: string;
  contact_email: string;
  contact_phone: string;
  provisioned_phone_number: string;
  consent_disclosure: string;
  privacy_clause: string;
  legal_placeholder: string;
  consent_checked: boolean;
};

export const NUMBER_CHOICES: { id: NumberType; title: string; timing: string; tradeoff: string }[] = [
  {
    id: "local",
    title: "Local number",
    timing: "A2P 10DLC, 3–10 business days",
    tradeoff: "Looks local to your customers. Carriers review the brand and campaign before texts go out at full volume.",
  },
  {
    id: "toll_free",
    title: "Toll-free number",
    timing: "888/833, 1–3 business days, fastest start",
    tradeoff: "Usually approved sooner. The number is an 8xx line, not a local area code.",
  },
];

export const TRACKER = ["draft", "number_provisioned", "submitted", "approved"] as const;

export const TRACKER_LABEL: Record<(typeof TRACKER)[number], string> = {
  draft: "Draft",
  number_provisioned: "Number provisioned",
  submitted: "Submitted",
  approved: "Approved",
};

export function trackerIndex(status: string): number {
  if (status === "in_review") return TRACKER.indexOf("submitted");
  if (status === "rejected") return TRACKER.indexOf("submitted");
  const found = TRACKER.indexOf(status as (typeof TRACKER)[number]);
  return found < 0 ? -1 : found;
}

export function choiceById(id: NumberType) {
  return NUMBER_CHOICES.find((item) => item.id === id) ?? NUMBER_CHOICES[0];
}
