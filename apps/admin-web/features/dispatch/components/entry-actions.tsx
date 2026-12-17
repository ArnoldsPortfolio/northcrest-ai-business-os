"use client";

import { Button } from "@/components/ui/button";
import { useState } from "react";
import { isoToLocalInput } from "../clock";
import { movedTimes } from "../move";

const FIELD = "mt-1 w-full rounded-xl border border-line bg-[var(--card)] px-3 py-2 text-sm";

/** Two taps to remove something: the first asks, the second does it. Nothing is lost by a stray tap. */
export function DeleteRow({ label, asking, onRemove }: { label: string; asking: string; onRemove: () => Promise<void> }) {
  const [confirming, setConfirming] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");

  async function run() {
    setPending(true);
    setError("");
    try {
      await onRemove();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "That did not work");
      setPending(false);
    }
  }

  return (
    <div className="mt-6 border-t border-line pt-4">
      {confirming ? (
        <div className="space-y-2">
          <p className="text-sm text-ink">{asking}</p>
          <div className="flex gap-2">
            <Button type="button" size="sm" disabled={pending} onClick={() => void run()}>
              {pending ? "Working" : "Yes, do it"}
            </Button>
            <Button type="button" size="sm" variant="outline" disabled={pending} onClick={() => setConfirming(false)}>
              Keep it
            </Button>
          </div>
        </div>
      ) : (
        <Button type="button" size="sm" variant="outline" onClick={() => setConfirming(true)}>
          {label}
        </Button>
      )}
      {error ? <p className="mt-2 text-sm text-ink">{error}</p> : null}
    </div>
  );
}

/** Pick another day and time. The length stays the same. */
export function MoveRow({
  startsAt,
  endsAt,
  timeZone,
  onMove,
}: {
  startsAt: string;
  endsAt: string;
  timeZone: string;
  onMove: (startsAt: string, endsAt: string) => Promise<void>;
}) {
  const local = isoToLocalInput(startsAt, timeZone);
  const [day, setDay] = useState(local.slice(0, 10));
  const [clock, setClock] = useState(local.slice(11));
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");

  async function submit() {
    if (!day || !clock) {
      setError("Pick a day and a time");
      return;
    }
    const [hours, minutes] = clock.split(":").map(Number);
    const next = movedTimes(startsAt, endsAt, day, hours * 60 + minutes, timeZone);
    setPending(true);
    setError("");
    try {
      await onMove(next.startsAt, next.endsAt);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "That did not move");
      setPending(false);
    }
  }

  return (
    <div className="mt-6 border-t border-line pt-4">
      <p className="text-sm font-medium">Move to another time</p>
      <div className="mt-2 grid grid-cols-2 gap-2">
        <label className="block text-xs text-muted">
          Day
          <input className={FIELD} type="date" value={day} onChange={(event) => setDay(event.target.value)} />
        </label>
        <label className="block text-xs text-muted">
          Time
          <input className={FIELD} type="time" value={clock} onChange={(event) => setClock(event.target.value)} />
        </label>
      </div>
      <Button type="button" size="sm" className="mt-3" disabled={pending} onClick={() => void submit()}>
        {pending ? "Moving" : "Move"}
      </Button>
      {error ? <p className="mt-2 text-sm text-ink">{error}</p> : null}
    </div>
  );
}
