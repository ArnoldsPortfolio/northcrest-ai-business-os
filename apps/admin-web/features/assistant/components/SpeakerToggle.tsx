"use client";

import { Button } from "@/components/ui/button";
import { Volume2, VolumeX } from "lucide-react";

export function SpeakerToggle({ enabled, onToggle }: { enabled: boolean; onToggle: () => void }) {
  const label = enabled ? "Mute spoken replies" : "Speak replies";
  const Icon = enabled ? Volume2 : VolumeX;
  return (
    <Button
      type="button"
      variant="outline"
      size="icon"
      className="h-11 w-11 xl:h-9 xl:w-9"
      aria-pressed={enabled}
      aria-label={label}
      title={label}
      onClick={onToggle}
    >
      <Icon className="h-4 w-4" />
    </Button>
  );
}
