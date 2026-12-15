"use client";

import type { Autonomy, NodePolicy } from "../spec/model";
import { policyError, policyExplanation } from "../spec/model";

const LEVELS: Autonomy[] = ["manual", "ask", "agent", "auto"];

export function AutonomyControl({ policy, onChange }: { policy: NodePolicy; onChange: (autonomy: Autonomy) => void }) {
  const problem = policyError({ ...policy, autonomy: policy.autonomy });
  return (
    <fieldset className="space-y-2">
      <legend className="text-xs font-semibold uppercase tracking-[0.16em] text-white/50">Autonomy</legend>
      <div className="flex flex-wrap gap-1">
        {LEVELS.map((level) => (
          <label key={level} className="rounded-full border border-white/20 px-2 py-1 text-xs capitalize text-white">
            <input type="radio" name="autonomy" className="mr-1" checked={policy.autonomy === level} onChange={() => onChange(level)} />
            {level}
          </label>
        ))}
      </div>
      <p className="text-sm text-white/80">{policyExplanation(policy)}</p>
      {problem ? (
        <p role="alert" className="text-sm text-red-300">
          {problem}
        </p>
      ) : null}
    </fieldset>
  );
}
