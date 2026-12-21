export type TeamChannel = {
  id: string;
  slug: string;
  name: string;
  kind: string;
};

export type TeamPerson = {
  id: string;
  full_name: string;
  handle: string;
  role: string;
  department: string;
  phone: string;
  sms_fallback_enabled: boolean;
};

export type TeamSmsOutcome = {
  user_id: string;
  status: string;
  reason: string;
  provider_id?: string;
};

export type TeamMessage = {
  id: string;
  author_user_id: string;
  author_name: string;
  body: string;
  mentioned_user_ids: string[];
  source: string;
  sms: TeamSmsOutcome[];
  created_at: string;
};

export type MentionChoice = { token: string; label: string };
