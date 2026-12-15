import { api } from "@/lib/api";
import type { SetupGuide } from "../guide-view";
import type { OnboardingPort } from "../ports";
import type { CompanyProfile, SetupState, SetupStatus } from "../types";

type SetupDto = {
  status: SetupStatus;
  profile: { business_name: string; city: string; trade: string };
  trades: { id: string; label: string }[];
  offers: { id: string; title: string; summary: string; steps: { title: string; detail: string }[] }[];
  offer_id: string;
  workflow_id: string;
};

export class ApiOnboardingAdapter implements OnboardingPort {
  constructor(private readonly request: <T>(path: string, init?: RequestInit) => Promise<T> = api) {}

  read(): Promise<SetupState> {
    return this.request<SetupDto>("/v1/onboarding").then(toState);
  }

  guide(): Promise<SetupGuide> {
    return this.request<SetupGuide>("/v1/onboarding/guide");
  }

  saveProfile(profile: CompanyProfile): Promise<SetupState> {
    return this.request<SetupDto>("/v1/onboarding/profile", {
      method: "PUT",
      body: JSON.stringify({
        business_name: profile.businessName,
        city: profile.city,
        trade: profile.trade,
      }),
    }).then(toState);
  }

  saveChoice(offerId: string): Promise<SetupState> {
    return this.request<SetupDto>("/v1/onboarding/choice", {
      method: "PUT",
      body: JSON.stringify({ offer_id: offerId }),
    }).then(toState);
  }

  finish(): Promise<SetupState> {
    return this.request<SetupDto>("/v1/onboarding/finish", { method: "POST" }).then(toState);
  }

  skip(): Promise<SetupState> {
    return this.request<SetupDto>("/v1/onboarding/skip", { method: "POST" }).then(toState);
  }

  reopen(): Promise<SetupState> {
    return this.request<SetupDto>("/v1/onboarding/reopen", { method: "POST" }).then(toState);
  }
}

function toState(dto: SetupDto): SetupState {
  return {
    status: dto.status,
    profile: {
      businessName: dto.profile.business_name,
      city: dto.profile.city,
      trade: dto.profile.trade,
    },
    trades: dto.trades,
    offers: dto.offers,
    offerId: dto.offer_id,
    workflowId: dto.workflow_id,
  };
}
