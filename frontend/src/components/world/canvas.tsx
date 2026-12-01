"use client";
import { useEffect, useRef, useState } from "react";
import { Crosshair, Maximize2, Minus, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { CameraControl } from "@/renderer/engine";
import { useWorld } from "@/store/world";
import type { PlacementTool } from "@/types/world";
import { placementLabels } from "./creator";

export function WorldCanvas({ onPlace }: { onPlace: (tool: PlacementTool, x: number, y: number) => void }) {
  const host = useRef<HTMLDivElement>(null);
  const viewport = useRef<HTMLDivElement>(null);
  const controls = useRef<CameraControl>(null);
  const placementCallback = useRef(onPlace);
  const [zoom, setZoom] = useState(1);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  const frame = useWorld((state) => state.frame);
  const connection = useWorld((state) => state.connection);
  const following = useWorld((state) => state.following);
  const placement = useWorld((state) => state.placement);
  useEffect(() => { placementCallback.current = onPlace; }, [onPlace]);
  useEffect(() => {
    const halt = new AbortController();
    void import("@/renderer/engine").then(async (renderer) => {
      if (halt.signal.aborted || !host.current) return;
      const control = await renderer.mountWorld(host.current, setZoom, halt.signal,
        (tool, x, y) => placementCallback.current(tool, x, y));
      if (!halt.signal.aborted) { controls.current = control; setReady(true); }
    }).catch(() => {
      if (!halt.signal.aborted) setError("The renderer could not start. Enable WebGL in your browser and reload.");
    });
    return () => { halt.abort(); controls.current = null; };
  }, []);

  async function fullscreen() {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await viewport.current?.requestFullscreen();
    } catch {
      setError("Fullscreen is unavailable in this browser.");
    }
  }

  return (
    <section className="viewport" ref={viewport} aria-label="Simulation viewport">
      <div className={placement ? "canvas-host placing" : "canvas-host"} data-testid="world-canvas" ref={host} />
      <div className="viewport-frame" aria-hidden="true"><i /><i /><i /><i /></div>
      <div className="viewport-title"><span className={connection === "live" ? "signal live" : "signal"} />{connection === "live" ? (frame?.playing ? "Live feed" : "Paused feed") : connection === "connecting" ? "Connecting" : "Reconnecting"}</div>
      <div className="viewport-coordinates">{frame ? `${frame.width} × ${frame.height} u` : "—"}</div>
      {!frame && <div className="viewport-empty"><strong>{connection === "offline" ? "Simulation connection lost" : "Opening microscope feed"}</strong><span>{connection === "offline" ? "Reconnecting automatically…" : "Waiting for the simulation server…"}</span></div>}
      {frame && !ready && !error && <div className="viewport-empty" role="status"><strong>Preparing the microscope</strong><span>Loading the rendering engine…</span></div>}
      {error && <p role="alert" className="viewport-error">{error}</p>}
      {placement && <div className="placement-indicator">{placementLabels[placement]} · Select a position</div>}
      <div className="viewport-legend"><span><i className="legend-cell" />Organisms</span><span><i className="legend-food" />Nutrients</span></div>
      <div className="camera-tools">
        {following && <span className="following-label">Following</span>}
        <span className="zoom-label" aria-label="Magnification">{zoom.toFixed(1)}×</span>
        <Button size="icon" variant="ghost" title="Zoom out" aria-label="Zoom out" disabled={!frame || !ready} onClick={() => controls.current?.zoom(0.8)}><Minus size={17} /></Button>
        <Button size="icon" variant="ghost" title="Zoom in" aria-label="Zoom in" disabled={!frame || !ready} onClick={() => controls.current?.zoom(1.25)}><Plus size={17} /></Button>
        <Button size="icon" variant="ghost" title="Fit world" aria-label="Fit world" disabled={!frame || !ready} onClick={() => controls.current?.fit()}><Crosshair size={17} /></Button>
        <Button size="icon" variant="ghost" title="Toggle fullscreen" aria-label="Toggle fullscreen" onClick={() => void fullscreen()}><Maximize2 size={16} /></Button>
      </div>
    </section>
  );
}
