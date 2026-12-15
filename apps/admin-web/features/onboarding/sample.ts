import type { SetupOffer, SetupState, TradeOption } from "./types";

/** Offline copy for the mock desk. The API list in northcrest_onboarding.offers is the source of truth. */
export const SAMPLE_TRADES: TradeOption[] = [
  { id: "landscaping", label: "Landscaping" },
  { id: "turf", label: "Turf and lawns" },
  { id: "pavers", label: "Pavers" },
  { id: "plumbing", label: "Plumbing" },
  { id: "electrical", label: "Electrical" },
  { id: "climate", label: "Heating and cooling" },
  { id: "other", label: "Something else" },
];

export const SAMPLE_OFFERS: SetupOffer[] = [
  {
    id: "leads",
    title: "Answer and follow up with new leads",
    summary: "When someone asks about a job, we take their details and get back to them.",
    steps: [
      { title: "Someone reaches out", detail: "A form on your site, a phone call, or a friend sends them your way." },
      { title: "We save the details", detail: "Their name, phone, and what they need stay with your company." },
      { title: "We reply", detail: "A text or an email, based on how they want to hear from you." },
      { title: "Your team sees it", detail: "If a person should take it from here, it shows up for you." },
    ],
  },
  {
    id: "visits",
    title: "Book the visit on your calendar",
    summary: "When a customer is ready, we hold a time so two crews are not sent to the same hour.",
    steps: [
      { title: "They pick a time", detail: "A window that works for them and for a crew." },
      { title: "We hold that time", detail: "Nobody else can take the same visit." },
      { title: "The crew gets the job", detail: "Who is going, and when, is on the schedule." },
      { title: "The customer is reminded", detail: "A note before the visit so they expect you." },
    ],
  },
  {
    id: "bills",
    title: "Send the bill when the job is done",
    summary: "After the work is finished, we write the bill and show what is still unpaid.",
    steps: [
      { title: "The crew marks it done", detail: "The visit closes when the work is finished." },
      { title: "We write the bill", detail: "What was done, and what is owed." },
      { title: "The customer can pay", detail: "They get a clear way to pay the balance." },
      { title: "You see what is open", detail: "Paid and unpaid stay in one list." },
    ],
  },
  {
    id: "reviews",
    title: "Ask happy customers for a review",
    summary: "After a job is paid, we ask how it went. A poor rating stays private.",
    steps: [
      { title: "We ask how it went", detail: "A short note after the job is paid." },
      { title: "A good rating can be public", detail: "They can share it where new customers look." },
      { title: "A poor rating stays private", detail: "You hear about it first, so you can make it right." },
      { title: "You see the ones that need you", detail: "Nothing unhappy is sent out on its own." },
    ],
  },
];

export function sampleState(status: SetupState["status"] = "skipped"): SetupState {
  return {
    status,
    profile: { businessName: "Silver Mesa Landscapes", city: "", trade: "" },
    trades: SAMPLE_TRADES,
    offers: SAMPLE_OFFERS,
    offerId: "",
    workflowId: "",
  };
}
