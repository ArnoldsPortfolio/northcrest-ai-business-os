"use client";

import { Handle, Position } from "@xyflow/react";
import type { CSSProperties } from "react";

/** Invisible anchors. React Flow needs them in the DOM to place edges; the card design stays the same. */
const ANCHOR: CSSProperties = {
  width: 1,
  height: 1,
  minWidth: 0,
  minHeight: 0,
  opacity: 0,
  border: "none",
  background: "transparent",
};

/** Left-to-right flow: incoming on the left, outgoing on the right. */
export function NodeHandles({ connectable }: { connectable: boolean }) {
  return (
    <>
      <Handle
        type="target"
        position={Position.Left}
        isConnectable={connectable}
        isConnectableStart={connectable}
        isConnectableEnd={connectable}
        style={ANCHOR}
      />
      <Handle
        type="source"
        position={Position.Right}
        isConnectable={connectable}
        isConnectableStart={connectable}
        isConnectableEnd={connectable}
        style={ANCHOR}
      />
    </>
  );
}
