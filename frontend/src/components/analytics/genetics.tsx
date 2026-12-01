"use client";

import { useEffect, useState } from "react";
import { Dna } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Bars } from "@/components/research/charts";
import { request } from "@/lib/api";
import { histogram } from "@/lib/research-math";

type Genetics = { genetic_distance: number | null; genetic_sample: number; traits: Record<string, number[]>;
  mutations: { tick: number; parent: number; offspring: number; physical: boolean; structural: boolean; genome_changed: boolean }[] };

export function GeneticsPanel({ epoch }: { epoch?: number }) {
  const [expanded, setExpanded] = useState(false);
  const [generation, refresh] = useState(0);
  const [reading, setReading] = useState<{ epoch: number; values: Genetics } | null>(null);
  const [trait, setTrait] = useState("size");
  const [error, setError] = useState("");
  const data = reading?.epoch === epoch ? reading?.values : undefined;
  useEffect(() => {
    if (!expanded || !epoch) return;
    const controller = new AbortController();
    void request<Genetics>(`/api/world/analytics?epoch=${epoch}`, undefined, controller.signal).then((values) => {
      setReading({ epoch, values }); setError("");
    }).catch((failure) => { if (!controller.signal.aborted) setError(failure.message); });
    return () => controller.abort();
  }, [epoch, expanded, generation]);

  return <details className="instrument" onToggle={(event) => setExpanded(event.currentTarget.open)}>
    <summary><Dna size={16} /><span>Genetic measurements</span></summary>
    {expanded && <div className="instrument-body">
      {error && <p className="error-text" role="alert">{error}</p>}
      {!data && !error && <p className="muted" role="status">Sampling current genomes…</p>}
      {data && <>
        <dl className="readouts"><div><dt>Mean sampled genetic distance</dt><dd>{data.genetic_distance?.toFixed(3) ?? "—"}</dd></div>
          <div><dt>Genomes in distance sample</dt><dd>{data.genetic_sample}</dd></div></dl>
        <label className="field-label">Trait distribution<select value={trait} onChange={(event) => setTrait(event.target.value)}>
          {Object.keys(data.traits).map((name) => <option key={name} value={name}>{name}</option>)}</select></label>
        {!!data.traits[trait]?.length && <Bars data={histogram(data.traits[trait])} x="score" keys={[{ key: "count", label: "Organisms" }]} />}
        <p className="muted">Recent mutations in natural births</p>
        {data.mutations.length ? <ul className="lineage-branch">{data.mutations.slice(-6).reverse().map((row) =>
          <li key={row.offspring}>#{row.parent} → #{row.offspring} · {row.structural ? "Topology changed" : row.physical ?
            "Physical traits changed" : row.genome_changed ? "Neural parameters changed" : "Inherited genome unchanged"}</li>
        )}</ul> : <p className="muted">No natural births recorded yet.</p>}
      </>}
      <Button size="sm" variant="outline" onClick={() => refresh(generation + 1)}>Refresh sample</Button>
    </div>}
  </details>;
}
