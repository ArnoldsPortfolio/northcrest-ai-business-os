/** Types and small helpers for the Marketing screen: lead forms and email campaigns. */

export type FormDto = {
  id: string;
  name: string;
  token: string;
  title: string;
  source: string;
  active: boolean;
  submissions: number;
  link: string;
  embed: string;
  offer_updates: boolean;
};
export type CampaignDto = {
  id: string;
  name: string;
  subject: string;
  body: string;
  status: "draft" | "sending" | "sent";
  sent_count: number;
  failed_count: number;
};
export type MarketingDto = {
  company: string;
  mailing_address: string;
  subscribed: number;
  unsubscribed: number;
  campaigns: CampaignDto[];
  email_ready: boolean;
};

export const SAMPLE_FORMS: FormDto[] = [
  {
    id: "f1",
    name: "Website contact form",
    token: "sample-token-0123456789abcdef",
    title: "Request a free quote",
    source: "web form",
    active: true,
    submissions: 14,
    link: "https://example.test/v1/f/sample-token-0123456789abcdef",
    embed:
      '<iframe src="https://example.test/v1/f/sample-token-0123456789abcdef" width="100%" height="560" style="border:0" title="Contact form"></iframe>',
    offer_updates: true,
  },
];
export const SAMPLE_MARKETING: MarketingDto = {
  company: "Summit Peak Heating & Air",
  mailing_address: "",
  subscribed: 42,
  unsubscribed: 3,
  campaigns: [
    {
      id: "c1",
      name: "Fall tune-up",
      subject: "Book your fall tune-up",
      body: "Hi {first_name}, ...",
      status: "draft",
      sent_count: 0,
      failed_count: 0,
    },
  ],
  email_ready: false,
};

export function peopleCount(text: string): number {
  return text.split("\n").filter((line) => /\S+@\S+\.\S+/.test(line)).length;
}

export function campaignLine(campaign: CampaignDto): string {
  if (campaign.status === "draft") return "Draft. Not sent yet.";
  const failed = campaign.failed_count > 0 ? `, ${campaign.failed_count} failed` : "";
  const more = campaign.status === "sending" ? ". More people are waiting." : "";
  return `Sent to ${campaign.sent_count}${failed}${more}`;
}

export function sendLabel(campaign: CampaignDto): string {
  return campaign.status === "sending" ? "Send next batch" : "Send to everyone";
}

export function canSend(campaign: CampaignDto, data: MarketingDto): string {
  if (campaign.status === "sent") return "Already sent.";
  if (!data.email_ready) return "Email is not set up yet.";
  if (!data.mailing_address.trim()) return "Add your mailing address first.";
  if (data.subscribed === 0) return "No one is subscribed yet.";
  return "";
}
