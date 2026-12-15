export type SetupStatus = "needed" | "completed" | "skipped";

export type TradeOption = { id: string; label: string };

export type SetupStepCopy = { title: string; detail: string };

export type SetupOffer = {
  id: string;
  title: string;
  summary: string;
  steps: SetupStepCopy[];
};

export type CompanyProfile = {
  businessName: string;
  city: string;
  trade: string;
};

export type SetupState = {
  status: SetupStatus;
  profile: CompanyProfile;
  trades: TradeOption[];
  offers: SetupOffer[];
  offerId: string;
  workflowId: string;
};

export type JourneyStep = "welcome" | "business" | "choice" | "preview" | "done";
