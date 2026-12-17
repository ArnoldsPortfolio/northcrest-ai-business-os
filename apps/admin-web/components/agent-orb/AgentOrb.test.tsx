import { readFileSync } from "node:fs";
import path from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { AgentOrb } from "./AgentOrb";
import { orbForAgentKey, orbStateFrom } from "./orb";

const assets = path.resolve(import.meta.dirname, "../../public/agents");

function markup(state: "idle" | "listening" | "speaking") {
  return renderToStaticMarkup(<AgentOrb agent="assistant" state={state} size={40} />);
}

function keyframeBodies(css: string): string[] {
  const bodies: string[] = [];
  const start = /@keyframes\s+[\w-]+\s*\{/g;
  for (const match of css.matchAll(start)) {
    const open = (match.index ?? 0) + match[0].length - 1;
    let depth = 0;
    for (let index = open; index < css.length; index += 1) {
      if (css[index] === "{") depth += 1;
      if (css[index] === "}") depth -= 1;
      if (depth === 0) {
        bodies.push(css.slice(open + 1, index));
        break;
      }
    }
  }
  return bodies;
}

describe("AgentOrb states", () => {
  it("switches the state class and keeps the idle float under every state", () => {
    const idle = markup("idle");
    expect(idle).toContain("agent-orb--idle");
    expect(idle).toContain("agent-orb__float");
    expect(idle).not.toContain("agent-orb--listening");
    expect(idle).not.toContain("agent-orb--speaking");
    expect(idle).toContain('aria-label="Personal Assistant Agent, idle"');

    const listening = markup("listening");
    expect(listening).toContain("agent-orb--listening");
    expect(listening).toContain("agent-orb__float");
    expect(listening).toContain("agent-orb__ring");
    expect(listening).not.toContain("agent-orb--speaking");
    expect(listening).toContain('aria-label="Personal Assistant Agent, listening"');

    const speaking = markup("speaking");
    expect(speaking).toContain("agent-orb--speaking");
    expect(speaking).toContain("agent-orb__float");
    expect(speaking).toContain("agent-orb__speak");
    expect(speaking).not.toContain("agent-orb--listening");
    expect(speaking).toContain('aria-label="Personal Assistant Agent, speaking"');
  });

  it("points each agent at its own file and size", () => {
    const html = renderToStaticMarkup(<AgentOrb agent="sales" state="idle" size={24} />);
    expect(html).toContain('src="/agents/sales-orb.svg"');
    expect(html).toContain('data-size="24"');
    expect(html).toContain("width:24px");
  });

  it("hides the label when the parent already names the control", () => {
    const html = renderToStaticMarkup(<AgentOrb agent="receptionist" state="listening" size={96} decorative />);
    expect(html).toContain('aria-hidden="true"');
    expect(html).not.toContain("aria-label");
    expect(html).toContain('src="/agents/receptionist-orb.svg"');
  });
});

describe("orb motion stylesheet", () => {
  const css = readFileSync(path.join(import.meta.dirname, "agent-orb.css"), "utf8");

  it("animates only transform and opacity", () => {
    const bodies = keyframeBodies(css);
    expect(bodies.length).toBe(4);
    for (const body of bodies) {
      const props = [...body.matchAll(/(?:^|\s)([a-z-]+)\s*:/g)].map((match) => match[1]);
      expect(props.length).toBeGreaterThan(0);
      for (const prop of props) expect(["transform", "opacity"]).toContain(prop);
    }
    expect(css).toContain("translateY(-3px) rotate(-3deg) scale(1.04)");
    expect(css).toContain("animation: agent-orb-idle 5s ease-in-out infinite");
  });

  it("turns motion off under prefers-reduced-motion and leaves a still state mark", () => {
    const query = css.split("@media (prefers-reduced-motion: reduce)")[1] ?? "";
    expect(query).toContain("animation: none");
    expect(query).toContain(".agent-orb--listening .agent-orb__ring");
    expect(query).toContain(".agent-orb--speaking .agent-orb__speak");
    expect(css).not.toMatch(/feGaussianBlur|filter:/);
  });
});

describe("which agent gets an orb", () => {
  it("maps the three product agents and leaves the rest unmarked", () => {
    expect(orbForAgentKey("personal-assistant")).toBe("assistant");
    expect(orbForAgentKey("cs-voice-receptionist")).toBe("receptionist");
    expect(orbForAgentKey("voice")).toBe("receptionist");
    expect(orbForAgentKey("sales-lead-follow-up")).toBe("sales");
    expect(orbForAgentKey("follow_up")).toBe("sales");
    expect(orbForAgentKey("sales-quotes")).toBeNull();
    expect(orbForAgentKey(null)).toBeNull();
  });

  it("lets speaking replace listening on the header", () => {
    expect(orbStateFrom(false, false)).toBe("idle");
    expect(orbStateFrom(true, false)).toBe("listening");
    expect(orbStateFrom(true, true)).toBe("speaking");
  });
});

describe("orb files", () => {
  it("uses radial gradients and a lowered shadow, with no filter chain", () => {
    for (const file of ["receptionist-orb.svg", "assistant-orb.svg", "sales-orb.svg"]) {
      const svg = readFileSync(path.join(assets, file), "utf8");
      expect(svg).toContain("<radialGradient");
      expect(svg).toContain("<ellipse");
      expect(svg.match(/<filter/g) ?? []).toHaveLength(0);
      const body = Number(svg.match(/<circle cx="48" cy="38" r="24"/)?.length ? 38 : Number.NaN);
      const shadow = Number(svg.match(/<ellipse cx="48" cy="(\d+)"/)?.[1]);
      expect(body).toBe(38);
      expect(shadow).toBeGreaterThan(body + 24);
    }
  });
});
