export type TonePreset = "warmer" | "more_formal" | "more_casual";

export type Personality = {
  name: string;
  roleSummary: string;
  formality: number;
  verbosity: number;
  energy: number;
  greeting: string;
};

export type PersonalityChoice = { preset: TonePreset } | { roleSummary: string };

export type RunNote = {
  id: string;
  name: string;
  status: string;
  at: string;
};
