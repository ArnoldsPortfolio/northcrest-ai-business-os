"use client";

import "./agent-orb.css";
import { type OrbAgent, type OrbSize, type OrbState, orbAsset, orbLabel } from "./orb";

type Props = {
  agent: OrbAgent;
  state: OrbState;
  size?: OrbSize;
  decorative?: boolean;
};

/** One mascot. Idle drift is CSS. Listening and speaking add a layer on top. */
export function AgentOrb({ agent, state, size = 40, decorative = false }: Props) {
  const label = orbLabel(agent, state);
  return (
    <span
      className={`agent-orb agent-orb--${agent} agent-orb--${state}`}
      data-agent={agent}
      data-state={state}
      data-size={size}
      style={{ width: size, height: size }}
      role={decorative ? undefined : "img"}
      aria-label={decorative ? undefined : label}
      aria-hidden={decorative ? true : undefined}
    >
      <span className="agent-orb__glow" />
      <span className="agent-orb__ring" />
      <span className="agent-orb__float">
        <img className="agent-orb__art" src={orbAsset(agent)} alt="" draggable={false} />
        <span className="agent-orb__speak" />
      </span>
    </span>
  );
}
