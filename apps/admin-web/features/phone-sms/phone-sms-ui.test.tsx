import { NumberOnboarding } from "@/features/phone-sms/NumberOnboarding";
import { PhoneSmsHub } from "@/features/phone-sms/PhoneSmsHub";
import { SmsPolicyScreen } from "@/features/phone-sms/SmsPolicyScreen";
// @vitest-environment happy-dom
import { act } from "react";
import { createElement } from "react";
import { createRoot } from "react-dom/client";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.fn();
let onboarding: Record<string, unknown> | null = null;

vi.mock("@/lib/api", () => ({ api: (...args: unknown[]) => api(...args) }));
vi.mock("@/lib/use-resource", () => ({
  useResource: () => ({ data: onboarding, status: onboarding ? "ready" : "loading", reload: () => undefined }),
}));
vi.mock("@/features/intake/TextingPanel", () => ({ TextingPanel: () => createElement("div", null, "Texting panel") }));
vi.mock("@/features/intake/VoicePanel", () => ({ VoicePanel: () => createElement("div", null, "Voice panel") }));

const policy = {
  legal_business_name: "Summit Peak Heating & Air",
  business_address: "100 Market Street, Denver, CO",
  website_url: "https://summitpeak.example",
  contact_name: "Jordan Hale",
  contact_email: "jordan.hale@summitpeak.example",
  contact_phone: "+13035550100",
  provisioned_phone_number: "+18335550101",
  consent_disclosure: "Reply STOP to opt out, HELP for help. Message and data rates may apply.",
  privacy_clause: "Mobile opt-in data will not be shared with third parties or affiliates for marketing or promotional purposes.",
  legal_placeholder: "Placeholder for Arnold or counsel.",
  consent_checked: false,
};

const blank = {
  registration_status: "not_started",
  number_type: null,
  preferred_area_code: "",
  provisioned_phone_number: "",
  legal_business_name: "",
  ein_last4: "",
  business_address: "",
  website_url: "",
  contact_name: "",
  contact_email: "",
  contact_phone: "",
  opt_in_slug: "",
  hosted_policy_url: "",
  registration_label: "Not started",
  rejection_reason: "",
  live_provisioning: false,
  provisioner_live: false,
  webhooks: { sms_url: "", voice_url: "", status_url: "" },
};

describe("public SMS policy page", () => {
  it("shows the business, an unchecked consent box, and the carrier privacy clause", () => {
    const html = renderToStaticMarkup(createElement(SmsPolicyScreen, { page: policy }));
    expect(html).toContain("Summit Peak Heating &amp; Air");
    expect(html).toContain("Reply STOP to opt out, HELP for help. Message and data rates may apply.");
    expect(html).toContain("Mobile opt-in data will not be shared with third parties or affiliates for marketing or promotional purposes.");
    expect(html).toContain('type="checkbox"');
    expect(html).not.toContain("checked=");
    expect(html).toContain("Placeholder for Arnold or counsel.");
  });
});

describe("Phone and SMS hub", () => {
  beforeEach(() => {
    onboarding = blank;
  });

  it("names the dedicated settings area and keeps texting reachable", () => {
    const html = renderToStaticMarkup(createElement(PhoneSmsHub));
    expect(html).toContain("Phone &amp; SMS");
    expect(html).toContain("Get a number");
    expect(html).toContain("Texting");
    expect(html).toContain("Phone receptionist");
  });
});

describe("local vs toll-free wizard", () => {
  beforeEach(() => {
    api.mockReset();
    onboarding = blank;
  });

  it("offers local and toll-free choices with the stated timing", async () => {
    const host = document.createElement("div");
    document.body.append(host);
    const root = createRoot(host);
    await act(async () => {
      root.render(createElement(NumberOnboarding));
    });
    expect(host.textContent).toContain("Local number");
    expect(host.textContent).toContain("A2P 10DLC, 3–10 business days");
    expect(host.textContent).toContain("Toll-free number");
    expect(host.textContent).toContain("888/833, 1–3 business days, fastest start");
    root.unmount();
    host.remove();
  });
});
