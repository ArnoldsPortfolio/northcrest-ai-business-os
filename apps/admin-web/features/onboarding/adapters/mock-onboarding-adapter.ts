import type { SetupGuide } from "../guide-view";
import type { OnboardingPort } from "../ports";
import { sampleState } from "../sample";
import type { CompanyProfile, SetupState } from "../types";

export class MockOnboardingAdapter implements OnboardingPort {
  private state: SetupState;

  constructor(status: SetupState["status"] = "skipped") {
    this.state = sampleState(status);
  }

  async read(): Promise<SetupState> {
    return this.state;
  }

  async guide(): Promise<SetupGuide> {
    const ready = Boolean(this.state.profile.businessName && this.state.profile.city && this.state.profile.trade);
    return {
      note: "",
      steps: [
        {
          id: "company",
          label: "Confirm your company",
          detail: "Name, city, and the work you do.",
          state: ready ? "done" : "pending",
          href: "/onboarding",
          action: "Confirm company",
          internal: false,
        },
      ],
    };
  }

  async saveProfile(profile: CompanyProfile): Promise<SetupState> {
    this.state = { ...this.state, status: "needed", profile: { ...profile } };
    return this.state;
  }

  async saveChoice(offerId: string): Promise<SetupState> {
    this.state = { ...this.state, offerId };
    return this.state;
  }

  async finish(): Promise<SetupState> {
    this.state = { ...this.state, status: "completed", workflowId: "mock-first" };
    return this.state;
  }

  async skip(): Promise<SetupState> {
    this.state = { ...this.state, status: "skipped" };
    return this.state;
  }

  async reopen(): Promise<SetupState> {
    this.state = { ...this.state, status: "needed" };
    return this.state;
  }
}
