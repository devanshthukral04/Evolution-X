"use client";

import { useState, type FormEvent } from "react";
import { SlidersHorizontal } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useWorld } from "@/store/world";
import type { Ecosystem, PlacementTool } from "@/types/world";

export const placementLabels: Record<PlacementTool, string> = {
  spawn: "Spawn organism", spawn_predator: "Spawn predator", food: "Add nutrient",
  obstacle: "Place obstacle", remove_obstacle: "Remove obstacle",
};

export function Creator({ ecosystem, enabled, onCommand }: {
  ecosystem: Ecosystem; enabled: boolean; onCommand: (type: string, data?: object) => void;
}) {
  const placement = useWorld((state) => state.placement);
  const setPlacement = useWorld((state) => state.setPlacement);
  const [selection, setRegion] = useState("genesis");
  const biome = ecosystem.regions.find((item) => item.id === selection) ?? ecosystem.regions[0];
  const region = biome.id;
  const send = (event: FormEvent<HTMLFormElement>, action: (data: FormData) => void) => {
    event.preventDefault();
    action(new FormData(event.currentTarget));
  };
  return <details className="instrument">
    <summary><SlidersHorizontal size={16} /><span>Creator tools</span></summary>
    <div className="instrument-body creator-body">
      <label className="field-label">Placement tool<select aria-label="Placement tool" value={placement ?? ""} disabled={!enabled && !placement}
        onChange={(event) => setPlacement((event.target.value || null) as PlacementTool | null)}>
        <option value="">Inspect organisms</option>
        {Object.entries(placementLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select></label>
      <label className="field-label">Biome<select aria-label="Biome" value={region} onChange={(event) => setRegion(event.target.value)}>
        {ecosystem.regions.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select></label>
      <form className="creator-form" key={region} onSubmit={(event) => send(event, (data) => onCommand("tune", {
        region, temperature: Number(data.get("temperature")), nutrients: Number(data.get("nutrients")),
      }))}>
        <label className="field-label">Base temperature °C<input required name="temperature" type="number" step="0.1" min="-16" max="48"
          defaultValue={biome?.base_temperature.toFixed(1)} /></label>
        <label className="field-label">Nutrient growth<input required name="nutrients" type="number" step="0.01" min="0" max="2"
          defaultValue={biome?.base_nutrients.toFixed(2)} /></label>
        <Button size="sm" variant="outline" disabled={!enabled}>Apply biome settings</Button>
      </form>
      <form className="creator-form" onSubmit={(event) => send(event, (data) => onCommand("event", {
        region, kind: data.get("kind"), seconds: Number(data.get("seconds")),
      }))}>
        <label className="field-label">Environmental event<select name="kind" aria-label="Environmental event">
          <option value="drought">Drought</option><option value="flood">Flood</option><option value="toxic">Toxic event</option>
        </select></label>
        <label className="field-label">Duration (s)<input name="seconds" type="number" min="1" max="120" defaultValue="15" required /></label>
        <Button size="sm" variant="outline" disabled={!enabled}>Trigger event</Button>
      </form>
      <form className="creator-form" onSubmit={(event) => send(event, (data) =>
        onCommand("mutation", { value: Number(data.get("rate")) / 100 }))}>
        <label className="field-label">Weight and trait mutation (%)<input name="rate" type="number" min="0" max="100" defaultValue="30" required /></label>
        <Button size="sm" variant="outline" disabled={!enabled}>Apply mutation rate</Button>
      </form>
    </div>
  </details>;
}
