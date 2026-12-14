"use client";

import { BaseEdge, type EdgeProps, getBezierPath } from "@xyflow/react";

/** A curved connector with a dot traveling along it, the n8n data pulse. */
export function StudioEdge(props: EdgeProps) {
  const [path] = getBezierPath(props);
  return (
    <>
      <BaseEdge id={props.id} path={path} style={{ stroke: "rgb(var(--fg) / 0.4)", strokeWidth: 1.6 }} />
      <circle r="3.2" fill="#f8fafc">
        <animateMotion dur="2.2s" repeatCount="indefinite" path={path} />
      </circle>
    </>
  );
}
