"use client";

import { api } from "@/lib/api";
import { useEffect, useState } from "react";

export type Technician = { id: string; name: string };

const FIELD = "mt-1 min-h-11 w-full rounded-xl border border-line bg-transparent px-3 py-2 text-sm";

/** The technicians a visit can be booked with. Loaded once per screen that needs them. */
export function useTechnicians(enabled: boolean): Technician[] {
  const [people, setPeople] = useState<Technician[]>([]);
  useEffect(() => {
    if (!enabled) return;
    api<{ technicians: Technician[] }>("/v1/leads/options")
      .then((result) => setPeople(result.technicians))
      .catch(() => setPeople([]));
  }, [enabled]);
  return people;
}

export function VisitFields({
  people,
  when,
  who,
  onWhen,
  onWho,
}: {
  people: Technician[];
  when: string;
  who: string;
  onWhen: (value: string) => void;
  onWho: (value: string) => void;
}) {
  return (
    <div className="grid gap-2 sm:grid-cols-2">
      <label className="block text-sm">
        Day and time
        <input className={FIELD} type="datetime-local" value={when} onChange={(event) => onWhen(event.target.value)} />
      </label>
      <label className="block text-sm">
        Who is going
        <select className={FIELD} value={who} onChange={(event) => onWho(event.target.value)}>
          <option value="">Choose a person</option>
          {people.map((person) => (
            <option key={person.id} value={person.id}>
              {person.name}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}
