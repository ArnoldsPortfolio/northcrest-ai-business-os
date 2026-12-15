import type { SetupGuide } from "./guide-view";
import type { CompanyProfile, SetupState } from "./types";

export interface OnboardingPort {
  read(): Promise<SetupState>;
  guide(): Promise<SetupGuide>;
  saveProfile(profile: CompanyProfile): Promise<SetupState>;
  saveChoice(offerId: string): Promise<SetupState>;
  finish(): Promise<SetupState>;
  skip(): Promise<SetupState>;
  reopen(): Promise<SetupState>;
}
