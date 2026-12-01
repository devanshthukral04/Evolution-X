"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowLeft, CircleHelp, Clock3, Copy, Dna, Leaf, Pause, Play, RotateCcw, Save, SlidersHorizontal, Sprout, Waypoints } from "lucide-react";
import { PopulationChart } from "@/components/analytics/population";
import { GeneticsPanel } from "@/components/analytics/genetics";
import { Inspector } from "@/components/inspector/inspector";
import { Header } from "@/components/layout/header";
import { PreferencesDialog } from "@/components/layout/preferences";
import { Button } from "@/components/ui/button";
import { WorldCanvas } from "@/components/world/canvas";
import { Creator } from "@/components/world/creator";
import { useWorldStream } from "@/hooks/use-world-stream";
import { command, duplicateWorld, saveWorld } from "@/lib/api";
import { usePreferences, useWorld } from "@/store/world";

export default function LivingWorldPage() {
  useWorldStream();
  const frame = useWorld((state) => state.frame);
  const connection = useWorld((state) => state.connection);
  const sensors = usePreferences((state) => state.sensors);
  const chemical = usePreferences((state) => state.chemical);
  const update = usePreferences((state) => state.update);
  const [settings, setSettings] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const persistence = frame?.persistence;
  useEffect(() => { void usePreferences.persist.rehydrate(); }, []);
  useEffect(() => {
    if (!persistence?.dirty || persistence.autosave) return;
    const warn = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ""; };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [persistence?.dirty, persistence?.autosave]);

  async function persist(duplicate: boolean) {
    if (!frame || busy) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const saved = await saveWorld(frame.epoch);
      useWorld.getState().accept(saved);
      if (duplicate && saved.persistence?.id) {
        const branch = await duplicateWorld(saved.persistence.id);
        setMessage(`Branch saved as ${branch.name}. Resume it from the World Library.`);
      }
    } catch (failure) { setError(failure instanceof Error ? failure.message : "Could not save the world."); }
    finally { setBusy(false); }
  }

  async function control(type: string, value?: number | object) {
    if (!frame || busy || connection !== "live") return;
    if (type === "reset" && persistence?.dirty &&
      !window.confirm("Reset this ecosystem and discard unsaved changes?")) return;
    setBusy(true);
    setError("");
    try {
      useWorld.getState().accept(await command(frame.epoch, type, value));
    } catch (error) {
      setError(error instanceof Error ? error.message : "Simulation command failed.");
    } finally {
      setBusy(false);
    }
  }

  const metrics = frame?.metrics;
  const deaths = metrics ? Object.values(metrics.deaths).reduce((sum, count) => sum + count, 0) : null;
  const enabled = !!frame && !busy && connection === "live";

  return (
    <>
      <Header active="world" settings={() => setSettings(true)} />
      <main className="world-shell">
        <div className="world-heading">
          <div>
            <Link href="/" className="back-link"><ArrowLeft size={14} />World Library</Link>
            <div className="world-title"><h1>{frame?.name ?? "Living World"}</h1><span className="title-tag">Living World</span></div>
          </div>
          <div className="playback" aria-label="Playback controls">
            <Button size="sm" variant="outline" disabled={!enabled} onClick={() => void persist(false)}><Save size={15} /> Save world</Button>
            <Button size="sm" disabled={!enabled} onClick={() => void control(frame?.playing ? "pause" : "play")}>
              {frame?.playing ? <><Pause size={15} fill="currentColor" /> Pause</> : <><Play size={15} fill="currentColor" /> Play</>}
            </Button>
            <label className="speed"><Clock3 size={16} /><select aria-label="Simulation speed" value={frame?.speed ?? 1} disabled={!enabled} onChange={(event) => void control("speed", Number(event.target.value))}>
              {[0.25, 0.5, 1, 2, 4].map((value) => <option value={value} key={value}>{value}×</option>)}
            </select></label>
            <Button size="sm" variant="outline" disabled={!enabled} onClick={() => void control("reset")}><RotateCcw size={15} /> Reset</Button>
          </div>
        </div>
        {persistence && <div className="save-status" aria-live="polite">
          <span>{persistence.saved_at ? `Last saved ${new Date(persistence.saved_at).toLocaleTimeString()}` : "No saved snapshot"}</span>
          {persistence.dirty && <span>Unsaved changes</span>}
          {persistence.recovered && <span>Recovered from an earlier intact snapshot</span>}
          {message && <span>{message}</span>}
        </div>}
        {(error || persistence?.error) && <p className="error-text" role="alert">{error || persistence?.error}</p>}
        <div className="world-layout">
          <div className="stage">
            <div className="metrics-strip">
              <div><Dna size={16} /><span>Population</span><strong data-testid="population">{metrics?.population ?? "—"}</strong></div>
              <div><Leaf size={16} /><span>Nutrients</span><strong>{metrics?.food ?? "—"}</strong></div>
              <div><Sprout size={16} /><span>Births</span><strong>{metrics?.births ?? "—"}</strong></div>
              <div><Waypoints size={16} /><span>Deaths</span><strong>{deaths ?? "—"}</strong></div>
            </div>
            <WorldCanvas onPlace={(tool, x, y) => void control(tool, { x, y })} />
            <div className="stage-footer">
              <span><CircleHelp size={14} /> Drag to pan · Scroll to zoom · Select an organism to inspect</span>
              <span className="stage-tick">Seed {frame?.seed ?? "—"} <i /> Tick <strong data-testid="world-tick">{metrics?.tick ?? "—"}</strong></span>
            </div>
          </div>
          <aside className="world-sidebar" aria-label="Simulation instruments">
            <Inspector enabled={enabled} onCommand={(type, data) => void control(type, data)} />
            <details className="instrument" open>
              <summary><SlidersHorizontal size={16} /><span>World controls</span></summary>
              <div className="instrument-body">
                <label className="toggle-row">Sensor overlay<input type="checkbox" checked={sensors} onChange={(e) => update({ sensors: e.target.checked })} /></label>
                <label className="toggle-row">Chemical overlay<input type="checkbox" checked={chemical} onChange={(e) => update({ chemical: e.target.checked })} /></label>
                <dl className="readouts">
                  {frame?.extinction && <div><dt>Extinction response</dt><dd>{frame.extinction}</dd></div>}
                  <div><dt>Simulation time</dt><dd>{metrics ? metrics.simulation_seconds.toFixed(1) + " s" : "—"}</dd></div>
                  <div><dt>Founder genomes</dt><dd>{frame ? frame.stock === "champion" ? "Saved champion" : "Random neural" : "—"}</dd></div>
                  <div><dt>Deepest ancestry</dt><dd>{metrics?.deepest_ancestry ?? "—"}</dd></div>
                  {frame?.ecosystem && <div><dt>Season</dt><dd>{frame.ecosystem.season}</dd></div>}
                  {metrics?.ecology && <>
                    <div><dt>Predators / kills</dt><dd>{metrics.ecology.predators} / {metrics.ecology.predations}</dd></div>
                    <div><dt>Infected / recovered</dt><dd>{metrics.ecology.infected} / {metrics.ecology.recoveries}</dd></div>
                    <div><dt>Signal emissions</dt><dd>{metrics.ecology.signals}</dd></div>
                    <div><dt>Biome crossings</dt><dd>{metrics.ecology.migrations}</dd></div>
                  </>}
                </dl>
                {!!frame?.ecosystem?.hazards.length && <ul className="hazard-list">{frame.ecosystem.hazards.map((hazard) =>
                  <li key={hazard.region + hazard.kind}>{hazard.kind} · {frame.ecosystem?.regions.find((zone) => zone.id === hazard.region)?.name}</li>)}</ul>}
                {frame?.interventions?.length ? <ol className="hazard-list" aria-label="Extinction interventions">
                  {frame.interventions.slice(-6).map((row, index) => <li key={index}>Tick {row.tick} · {row.detail}</li>)}
                </ol> : null}
                <Button size="sm" variant="outline" disabled={!enabled} onClick={() => void persist(true)}><Copy size={14} /> Branch ecosystem</Button>
              </div>
            </details>
            {frame?.ecosystem && <Creator ecosystem={frame.ecosystem} enabled={enabled} onCommand={(type, data) => void control(type, data)} />}
            {frame?.species && <details className="instrument">
              <summary><Dna size={16} /><span>Species · {frame.species.active.length} active</span></summary>
              <div className="instrument-body">
                <dl className="readouts">{frame.species.active.map((species) => <div key={species.id}>
                  <dt><span className="species-swatch" style={{ background: species.color }} />{species.name}</dt><dd>{species.population}</dd>
                </div>)}</dl>
                {!!frame.species.events.length && <p className="muted">Latest: {frame.species.events.at(-1)?.kind} · species {frame.species.events.at(-1)?.species}</p>}
              </div>
            </details>}
            <PopulationChart />
            <GeneticsPanel epoch={frame?.epoch} />
          </aside>
        </div>
      </main>
      {settings && <PreferencesDialog onClose={() => setSettings(false)} />}
    </>
  );
}
