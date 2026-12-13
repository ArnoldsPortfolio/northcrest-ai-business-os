export type CatalogVoice = {
  id: string;
  name: string;
};

export type VoiceStatus = {
  available: boolean;
  fallback: "browser";
  modelId: string;
  defaultVoiceId: string;
  voices: CatalogVoice[];
};

export type ReplyPlayback = {
  onSendStart: () => void;
  onReply: (text: string) => void;
};

export interface ActivitySink {
  speaking(level: number): void;
  idle(): void;
}
