"use client";
import type { Arena, Fitness } from "@/types/research";

export function Numeric({ label, value, change, min, max, step = 1, help, disabled }: {
  label: string; value: number; change: (value: number) => void;
  min: number; max: number; step?: number; help?: string; disabled?: boolean;
}) {
  return <label className="research-field">
    <span>{label}</span><input aria-label={label} type="number" min={min} max={max} step={step} value={value}
      required disabled={disabled} onChange={(event) => change(Number(event.target.value))} />
    {help && <small>{help}</small>}
  </label>;
}

export function ArenaFields({ arena, change, version, prefix = "" }: {
  arena: Arena; change: (arena: Arena) => void; version?: number; prefix?: string;
}) {
  const edit = <K extends keyof Arena>(key: K, value: Arena[K]) => change({ ...arena, [key]: value });
  const advanced = arena.layout !== "legacy";
  return <div className="research-fields">
    <label className="research-field"><span>Environment</span>
      <select aria-label={prefix + "Environment"} value={arena.layout} onChange={(event) => {
        const layout = event.target.value as Arena["layout"];
        change(layout === "legacy" ? { ...arena, layout, predators: 0, stress: 0, focal: "prey" } : { ...arena, layout });
      }}>
        {version !== 2 && <option value="legacy">Legacy arena</option>}
        {version !== 1 && <>
          <option value="multi">Multi-biome</option><option value="genesis">Genesis Zone</option>
          <option value="frozen">Frozen Abyss</option><option value="toxic">Toxic Wasteland</option>
          <option value="predator">Predator Territory</option><option value="luminous">Luminous Forest</option>
        </>}
      </select></label>
    <Numeric label={prefix + "Colony size"} value={arena.population} min={1} max={60} change={(value) => edit("population", value)} />
    <Numeric label={prefix + "Resources (×)"} value={arena.resources} min={0.2} max={2} step={0.05} change={(value) => edit("resources", value)} />
    <Numeric label={prefix + "Predator fraction"} value={arena.predators} min={0} max={0.5} step={0.01} disabled={!advanced} change={(value) => edit("predators", value)} />
    <Numeric label={prefix + "Environmental stress"} value={arena.stress} min={0} max={1} step={0.05} disabled={!advanced} change={(value) => edit("stress", value)} />
    <Numeric label={prefix + "In-world mutation"} value={arena.mutation} min={0} max={1} step={0.01} change={(value) => edit("mutation", value)} />
    <label className="research-field"><span>Focal organism</span><select aria-label={prefix + "Focal organism"} value={arena.focal} disabled={!advanced}
      onChange={(event) => edit("focal", event.target.value as Arena["focal"])}>
      <option value="prey">Prey</option><option value="predator">Predator</option>
    </select></label>
    <label className="research-field"><span>Evaluation protocol</span><select aria-label={prefix + "Evaluation protocol"}
      value={arena.protocol ?? "legacy_colony"} onChange={(event) => edit("protocol", event.target.value as Arena["protocol"])}>
      <option value="matched_focal">Matched background colony</option><option value="legacy_colony">Legacy whole-colony policy</option>
    </select></label>
    <label className="research-check"><input type="checkbox" aria-label={prefix + "Chemical communication"} checked={advanced && arena.communication}
      disabled={!advanced} onChange={(event) => edit("communication", event.target.checked)} />Chemical communication</label>
  </div>;
}

export function FitnessFields({ fitness, change }: { fitness: Fitness; change: (value: Fitness) => void }) {
  return <div className="research-fields">{Object.entries(fitness).map(([name, value]) =>
    <Numeric key={name} label={name[0].toUpperCase() + name.slice(1) + " weight"} value={value} min={0} max={100} step={0.1}
      change={(value) => change({ ...fitness, [name]: value })} />)}
  </div>;
}
