"use client";

import { Sheet, SheetContent } from "@/components/ui/sheet";
import { api } from "@/lib/api";
import { usePorts } from "@/lib/ports";
import { useEffect, useState } from "react";
import { TonePanel } from "./TonePanel";
import type { HubAgent } from "./agents";
import type { Personality, TonePreset } from "./types";

type Hours = { start: string; end: string } | null;

/** Existing receptionist config. Tone still saves through the personality port. The rest is read. */
export function ReceptionistSettings({
  open,
  agent,
  profile,
  canEdit,
  pending,
  error,
  onPreset,
  onDescribe,
  onClose,
}: {
  open: boolean;
  agent: HubAgent;
  profile: Personality | null;
  canEdit: boolean;
  pending: boolean;
  error: string;
  onPreset: (preset: TonePreset) => void;
  onDescribe: (summary: string) => void;
  onClose: () => void;
}) {
  const { assistant } = usePorts();
  const [voice, setVoice] = useState("");
  const [hours, setHours] = useState<Hours>(null);
  const [hoursNote, setHoursNote] = useState("");

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    assistant
      .profile(agent.key)
      .then((next) => {
        if (!cancelled) setVoice(next.voice);
      })
      .catch(() => {
        if (!cancelled) setVoice("");
      });
    api<{ config?: { quiet_hours?: { start?: string; end?: string } } }>("/v1/settings")
      .then((row) => {
        if (cancelled) return;
        const window = row.config?.quiet_hours;
        if (window?.start && window.end) setHours({ start: window.start, end: window.end });
        else setHoursNote("After hours are not recorded.");
      })
      .catch(() => {
        if (!cancelled) setHoursNote("After hours could not be loaded.");
      });
    return () => {
      cancelled = true;
    };
  }, [open, agent.key, assistant]);

  return (
    <Sheet
      open={open}
      onOpenChange={(next) => {
        if (!next) onClose();
      }}
    >
      <SheetContent title="Receptionist settings">
        <div className="space-y-4">
          {profile ? (
            <TonePanel
              key={`${profile.roleSummary}-${profile.energy}-${profile.formality}`}
              agent={agent}
              profile={profile}
              canEdit={canEdit}
              pending={pending}
              error={error}
              onPreset={onPreset}
              onDescribe={onDescribe}
              onClose={onClose}
            />
          ) : (
            <p className="text-sm text-muted">{error || "Opening tone."}</p>
          )}
          <section className="space-y-1 text-sm">
            <h2 className="font-medium">Voice</h2>
            <p className="text-muted">{voice || "The voice name is not loaded yet."}</p>
          </section>
          <section className="space-y-1 text-sm">
            <h2 className="font-medium">Greeting</h2>
            <p className="text-muted">{profile?.greeting || "The greeting is not loaded yet."}</p>
          </section>
          <section className="space-y-1 text-sm">
            <h2 className="font-medium">Hours</h2>
            {hours ? (
              <p className="text-muted">
                After hours {hours.start} to {hours.end}. A call in that window waits for the next open hour.
              </p>
            ) : (
              <p className="text-muted">{hoursNote || "Loading hours."}</p>
            )}
          </section>
        </div>
      </SheetContent>
    </Sheet>
  );
}
