import type { CompanyProfile, JourneyStep, SetupOffer } from "./types";

const ORDER: JourneyStep[] = ["welcome", "business", "choice", "preview", "done"];

export class SetupJourney {
  constructor(private readonly step: JourneyStep = "welcome") {}

  current(): JourneyStep {
    return this.step;
  }

  forward(): SetupJourney {
    return new SetupJourney(this._shift(1));
  }

  back(): SetupJourney {
    return new SetupJourney(this._shift(-1));
  }

  private _shift(delta: number): JourneyStep {
    const index = ORDER.indexOf(this.step);
    const next = Math.min(ORDER.length - 1, Math.max(0, index + delta));
    return ORDER[next] ?? "welcome";
  }
}

export function profileReady(profile: CompanyProfile): string {
  if (!profile.businessName.trim()) return "Add the business name.";
  if (!profile.city.trim()) return "Add the city you work in.";
  if (!profile.trade) return "Choose what the company does.";
  return "";
}

export function choiceReady(offerId: string, offers: SetupOffer[]): string {
  if (offers.some((offer) => offer.id === offerId)) return "";
  return "Choose what to handle first.";
}

export function selectedOffer(offerId: string, offers: SetupOffer[]): SetupOffer | null {
  return offers.find((offer) => offer.id === offerId) ?? null;
}
