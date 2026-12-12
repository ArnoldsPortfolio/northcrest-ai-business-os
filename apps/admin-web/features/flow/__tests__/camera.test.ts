import { describe, expect, it } from "vitest";
import {
  FLAT_ELEVATION,
  ISO_AZIMUTH,
  ISO_ELEVATION,
  MAX_ZOOM,
  MIN_ZOOM,
  cameraOffset,
  fitZoom,
  poseFor,
  tiltFromPointer,
  zoomPercent,
} from "../camera-model";
import { buildCatalogGraph } from "../catalog";
import { graphBounds } from "../layout";
import { StudioCamera } from "../studio-camera";
import { agentKeyFor, buildPanelView, nodeIdForAgentKey } from "../view-models";

const graph = buildCatalogGraph();
const bounds = graphBounds(graph.nodes);
const viewport = { width: 1200, height: 640 };

function settle(camera: StudioCamera) {
  for (let i = 0; i < 240; i++) camera.step(1 / 60);
  return camera.frame();
}

describe("camera model", () => {
  it("maps the cursor to tilt with dead zones at both ends", () => {
    expect(tiltFromPointer(0)).toBe(1);
    expect(tiltFromPointer(0.1)).toBe(1);
    expect(tiltFromPointer(1)).toBe(0);
    expect(tiltFromPointer(0.5)).toBeCloseTo(0.5);
    expect(tiltFromPointer(0.3)).toBeGreaterThan(tiltFromPointer(0.6));
  });

  it("is top-down and axis aligned when flat, isometric when tilted", () => {
    expect(poseFor(0, 1)).toEqual({ elevation: FLAT_ELEVATION, azimuth: 0 });
    const iso = poseFor(1, 0);
    expect(iso.elevation).toBeCloseTo(ISO_ELEVATION);
    expect(iso.azimuth).toBeCloseTo(ISO_AZIMUTH);
    const [x, y, z] = cameraOffset(poseFor(0, 0), 10);
    expect(x).toBeCloseTo(0);
    expect(z).toBeCloseTo(0);
    expect(y).toBeCloseTo(10);
  });

  it("fits the whole graph in both views and stays in range", () => {
    const flat = fitZoom(bounds, viewport, poseFor(0, 0));
    const iso = fitZoom(bounds, viewport, poseFor(1, 0));
    expect(flat).toBeGreaterThanOrEqual(MIN_ZOOM);
    expect(iso).toBeLessThanOrEqual(MAX_ZOOM);
    expect(flat).not.toBeCloseTo(iso);
    expect(fitZoom(bounds, { width: 10, height: 10 }, poseFor(0, 0))).toBe(MIN_ZOOM);
  });

  it("shows 100% at the nominal card scale", () => {
    expect(zoomPercent(66)).toBe(100);
  });
});

describe("StudioCamera", () => {
  it("starts isometric and fitted", () => {
    const camera = new StudioCamera(bounds);
    camera.setViewport(viewport);
    const frame = camera.frame();
    expect(frame.tilt).toBeCloseTo(1);
    expect(frame.zoom).toBeCloseTo(fitZoom(bounds, viewport, poseFor(1, 0)));
  });

  it("flattens continuously as the cursor moves down, and returns as it moves up", () => {
    const camera = new StudioCamera(bounds);
    camera.setViewport(viewport);
    camera.pointerMoved(0.5);
    const mid = settle(camera).tilt;
    camera.pointerMoved(1);
    const flat = settle(camera).tilt;
    camera.pointerMoved(0);
    const iso = settle(camera).tilt;
    expect(mid).toBeGreaterThan(0.4);
    expect(mid).toBeLessThan(0.6);
    expect(flat).toBeLessThan(0.01);
    expect(iso).toBeGreaterThan(0.99);
  });

  it("ignores the cursor when cursor tilt is off and when in 2D", () => {
    const camera = new StudioCamera(bounds);
    camera.setViewport(viewport);
    camera.setManualTilt(0.7);
    camera.pointerMoved(1);
    expect(settle(camera).tilt).toBeCloseTo(0.7, 1);
    camera.setMode("2d");
    expect(settle(camera).tilt).toBeLessThan(0.01);
    camera.pointerMoved(0);
    expect(settle(camera).tilt).toBeLessThan(0.01);
    expect(camera.getSnapshot().mode).toBe("2d");
  });

  it("re-enables 3D with cursor tilt on reset", () => {
    const camera = new StudioCamera(bounds);
    camera.setViewport(viewport);
    camera.setMode("2d");
    camera.zoomBy(3);
    camera.pan(200, 100);
    camera.reset();
    const frame = settle(camera);
    expect(camera.getSnapshot()).toMatchObject({ mode: "3d", cursorTilt: true });
    expect(frame.tilt).toBeCloseTo(1, 1);
    expect(frame.zoom).toBeCloseTo(fitZoom(bounds, viewport, poseFor(1, 0)), 0);
  });

  it("clamps zoom and publishes snapshots only when something visible changes", () => {
    const camera = new StudioCamera(bounds);
    camera.setViewport(viewport);
    let notified = 0;
    camera.subscribe(() => {
      notified += 1;
    });
    camera.step(1 / 60);
    camera.step(1 / 60);
    expect(notified).toBe(0);
    camera.zoomBy(1000);
    expect(settle(camera).zoom).toBeCloseTo(MAX_ZOOM, 1);
    camera.zoomBy(0.0001);
    expect(settle(camera).zoom).toBeCloseTo(MIN_ZOOM, 1);
    expect(notified).toBeGreaterThan(0);
  });

  it("pans the target in world space", () => {
    const camera = new StudioCamera(bounds);
    camera.setViewport(viewport);
    camera.setMode("2d");
    const before = settle(camera).target;
    camera.pan(-120, 0);
    const after = settle(camera).target;
    expect(after.x).toBeGreaterThan(before.x);
    expect(after.z).toBeCloseTo(before.z);
  });
});

describe("auto fit", () => {
  it("re-fits as the view flattens until the user zooms, then stops", () => {
    const camera = new StudioCamera(bounds);
    camera.setViewport(viewport);
    camera.pointerMoved(1);
    const flat = settle(camera).zoom;
    expect(flat).toBeCloseTo(fitZoom(bounds, viewport, poseFor(0, 0)), 0);
    camera.zoomBy(2);
    camera.pointerMoved(0);
    const manual = settle(camera).zoom;
    expect(manual).toBeCloseTo(flat * 2, 0);
    camera.fit();
    expect(settle(camera).zoom).toBeCloseTo(fitZoom(bounds, viewport, poseFor(1, 0)), 0);
  });
});

describe("agent keys", () => {
  it("round-trips between node ids and agent keys", () => {
    for (const id of ["agent-intake", "agent-followup", "agent-summary", "agent-voice"]) {
      const node = graph.nodes.find((candidate) => candidate.id === id);
      expect(node && nodeIdForAgentKey(agentKeyFor(node))).toBe(id);
    }
  });
});

describe("node panel view", () => {
  it("lists inputs and outputs without the owns edges and names the owner", () => {
    const view = buildPanelView(graph, "f4");
    expect(view?.ownerLabel).toBe("Qualification");
    expect(view?.inputs.map((link) => link.nodeId).sort()).toEqual(["f2", "f3"]);
    expect(view?.outputs.map((link) => link.nodeId).sort()).toEqual(["f13", "f5"]);
    expect(view?.logsHref).toBe("/agents?agent=qualification");
  });

  it("falls back to the supervisor for flows with no declared agent and maps agent keys", () => {
    expect(buildPanelView(graph, "f6")?.ownerLabel).toBe("Supervisor (shared)");
    expect(buildPanelView(graph, "agent-followup")?.logsHref).toBe("/agents?agent=follow_up");
    expect(buildPanelView(graph, "agent-summary")?.logsHref).toBe("/agents?agent=manager_summary");
    expect(buildPanelView(graph, "nope")).toBeNull();
  });
});
