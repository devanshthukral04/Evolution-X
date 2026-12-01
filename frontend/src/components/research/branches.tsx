"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { Download, GitCompareArrows } from "lucide-react";
import { Button } from "@/components/ui/button";
import { request, savedWorlds } from "@/lib/api";
import type { Biome, Creature, Frame, Metrics, SavedWorld } from "@/types/world";

type Sample = { metrics: Metrics; creatures: Creature[]; food: Frame["food"]; regions: Biome[]; species: number };
type Comparison = { seed: number; initial_tick: number; settings: Record<string, string | number | null>;
  width: number; height: number; reference: Sample[]; alternative: Sample[]; recovered: boolean };

function Preview({ sample, width, height, label }: { sample: Sample; width: number; height: number; label: string }) {
  const element = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const context = element.current?.getContext("2d");
    if (!context) return;
    context.setTransform(640 / width, 0, 0, 375 / height, 0, 0);
    context.fillStyle = "#080d14";
    context.fillRect(0, 0, width, height);
    const palette: Record<string, string> = { teal: "#0e3736", ice: "#101f37", violet: "#241b3d", green: "#172e26", rose: "#372032" };
    for (const area of sample.regions) {
      context.fillStyle = palette[area.palette] ?? "#101923";
      const [x, y, w, h] = area.bounds;
      context.fillRect(x * width, y * height, w * width, h * height);
    }
    context.fillStyle = "#a3e635";
    for (const [, x, y] of sample.food) {
      context.globalAlpha = 0.55;
      context.fillRect(x, y, 0.9, 0.9);
    }
    for (const cell of sample.creatures) {
      context.globalAlpha = 0.38 + cell.health * 0.62;
      context.strokeStyle = cell.predator ? "#fb7185" : "#30e5d1";
      context.fillStyle = context.strokeStyle;
      context.beginPath();
      context.ellipse(cell.x, cell.y, cell.radius, Math.max(1, cell.radius * 0.72), cell.heading, 0, Math.PI * 2);
      context.stroke();
      context.beginPath();
      context.arc(cell.x, cell.y, Math.max(0.65, cell.energy * cell.radius * 0.5), 0, Math.PI * 2);
      context.fill();
    }
    context.globalAlpha = 1;
  }, [sample, width, height]);

  return <article className="branch-preview">
    <h3>{label}</h3><canvas width={640} height={375} ref={element} role="img" aria-label={label + " ecosystem at tick " + sample.metrics.tick} />
    <dl className="readouts">
      <div><dt>Population</dt><dd>{sample.metrics.population}</dd></div>
      <div><dt>Active species</dt><dd>{sample.species}</dd></div>
      <div><dt>Births</dt><dd>{sample.metrics.births}</dd></div>
      <div><dt>Deaths</dt><dd>{Object.values(sample.metrics.deaths).reduce((sum, value) => sum + value, 0)}</dd></div>
      <div><dt>Predators / kills</dt><dd>{sample.metrics.ecology?.predators ?? 0} / {sample.metrics.ecology?.predations ?? 0}</dd></div>
    </dl>
  </article>;
}

export function BranchComparison() {
  const [worlds, setWorlds] = useState<SavedWorld[] | null>(null);
  const [key, setKey] = useState("");
  const [expanded, setExpanded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [study, setStudy] = useState<Comparison | null>(null);
  const [position, setPosition] = useState(0);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!expanded) return;
    const controller = new AbortController();
    void savedWorlds(controller.signal).then((rows) => {
      setWorlds(rows);
      const requested = new URLSearchParams(window.location.search).get("world");
      setKey(rows.find((row) => row.id === requested)?.id ?? rows[0]?.id ?? "");
    }).catch((failure) => { if (!controller.signal.aborted) setError(failure.message); });
    return () => controller.abort();
  }, [expanded]);
  useEffect(() => {
    if (new URLSearchParams(window.location.search).has("world")) setExpanded(true);
  }, []);

  async function run(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError("");
    const form = new FormData(event.currentTarget);
    const settings = Object.fromEntries(["temperature", "nutrients", "mutation", "predator_fraction"].map((field) => {
      const value = String(form.get(field) ?? "");
      return [field, value.trim() === "" ? null : Number(value)];
    }));
    try {
      const result = await request<Comparison>("/api/worlds/compare", { world_id: key, ticks: Number(form.get("ticks")), region: form.get("region"), ...settings });
      setStudy(result); setPosition(result.reference.length - 1);
    } catch (failure) { setError(failure instanceof Error ? failure.message : "Could not compare the saved ecosystem."); }
    finally { setBusy(false); }
  }

  function download() {
    if (!study) return;
    const url = URL.createObjectURL(new Blob([JSON.stringify(study, null, 2)], { type: "application/json" }));
    const link = document.createElement("a");
    link.href = url; link.download = "evolutionx-branch-comparison.json"; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return <details className="research-panel branch-study" open={expanded} onToggle={(event) => setExpanded(event.currentTarget.open)}>
    <summary><GitCompareArrows size={17} /> Compare ecosystem branches</summary>
    <p className="muted">Both branches start from the same checkpoint and run for the same number of ticks. Leave fields blank to keep their saved values.</p>
    {error && <p className="error-text" role="alert">{error}</p>}
    {expanded && worlds === null && !error && <p className="muted" role="status">Loading saved worlds…</p>}
    {worlds?.length === 0 && <p className="muted">Save a world to run a branch comparison.</p>}
    {!!worlds?.length && <form onSubmit={run} className="branch-form">
      <div className="config-fields">
        <label>Saved world<select value={key} onChange={(event) => setKey(event.target.value)}>{worlds.map((world) =>
          <option value={world.id} key={world.id}>{world.name}</option>)}</select></label>
        <label>Comparison ticks<input name="ticks" type="number" min="10" max="120" defaultValue="90" required /></label>
        <label>Biome<select name="region" defaultValue="genesis">
          <option value="genesis">Genesis Zone</option><option value="frozen">Frozen Abyss</option>
          <option value="toxic">Toxic Wasteland</option><option value="predator">Predator Territory</option>
          <option value="luminous">Luminous Forest</option>
        </select></label>
        <label>Alternative temperature °C<input name="temperature" type="number" min="-16" max="48" step="0.1" /></label>
        <label>Alternative nutrients<input name="nutrients" type="number" min="0" max="2" step="0.01" /></label>
        <label>Alternative mutation probability<input name="mutation" type="number" min="0" max="1" step="0.01" /></label>
        <label>Alternative predator fraction<input name="predator_fraction" type="number" min="0" max="0.5" step="0.01" /></label>
      </div>
      <Button size="sm" variant="outline" disabled={!key || busy}>{busy ? "Comparing…" : "Compare branches"}</Button>
    </form>}
    {study && <section className="branch-results">
      <p className="muted">Seed {study.seed} · Checkpoint tick {study.initial_tick}{study.recovered ? " · Earlier intact snapshot" : ""}</p>
      <label className="field-label">Comparison frame · Tick {study.reference[position].metrics.tick}
        <input type="range" value={position} min={0} max={study.reference.length - 1} onChange={(event) => setPosition(Number(event.target.value))} />
      </label>
      <div className="branch-pair">
        <Preview label="Saved conditions" sample={study.reference[position]} width={study.width} height={study.height} />
        <Preview label="Alternative conditions" sample={study.alternative[position]} width={study.width} height={study.height} />
      </div>
      <Button size="sm" variant="outline" onClick={download}><Download size={14} />Export branch results</Button>
    </section>}
  </details>;
}
