"use client";
import { useEffect, useState, type CSSProperties } from "react";
import { Crosshair, Fingerprint, ScanLine } from "lucide-react";
import { Button } from "@/components/ui/button";
import { NeuralGraph } from "@/components/inspector/neural-graph";
import { inspect } from "@/lib/api";
import { saveCreatureGenome } from "@/lib/research";
import { useWorld } from "@/store/world";
import type { Inspection } from "@/types/world";

function Bar({ label, value, text, color }: { label: string; value: number; text: string; color?: string }) {
  return <div className="measure"><div><span>{label}</span><strong>{text}</strong></div>
    <progress aria-label={label} style={color ? { "--bar-color": color } as CSSProperties : undefined} max={1} value={value} /></div>;
}

export function Inspector({ enabled, onCommand }: {
  enabled: boolean; onCommand: (type: string, data: object) => void;
}) {
  const frame = useWorld((state) => state.frame);
  const id = useWorld((state) => state.selected);
  const select = useWorld((state) => state.select);
  const following = useWorld((state) => state.following);
  const follow = useWorld((state) => state.follow);
  const [report, setReport] = useState<Inspection | null>(null);
  const [error, setError] = useState("");
  const [libraryStatus, setLibraryStatus] = useState<{id: number; text: string} | null>(null);
  const epoch = frame?.epoch;
  useEffect(() => {
    if (id === null || epoch === undefined) return;
    const controller = new AbortController();
    let next: ReturnType<typeof setTimeout>;
    async function load() {
      try {
        const report = await inspect(epoch!, id!, controller.signal);
        setReport(report);
        setError("");
      } catch (failure) {
        if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : "Cannot inspect creature.");
      }
      if (!controller.signal.aborted) next = setTimeout(load, 450);
    }
    void load();
    return () => { controller.abort(); clearTimeout(next); };
  }, [id, epoch]);
  const detail = report?.id === id && report.epoch === epoch ? report : null;
  const biome = frame?.ecosystem?.regions.find((biome) => biome.id === detail?.region);

  return (
    <details className="instrument" open>
      <summary><ScanLine size={16} /><span>Creature inspector</span></summary>
      <div className="instrument-body inspector-body">
        <label className="field-label">Active organism<select aria-label="Active organism" value={id ?? ""} disabled={!frame?.creatures.length}
          onChange={(e) => { setError(""); select(e.target.value ? Number(e.target.value) : null); }}>
          <option value="">Select an organism</option>
          {frame?.creatures.map((cell) => <option key={cell.id} value={cell.id}>Organism #{cell.id}</option>)}
        </select></label>
        {id === null ? <div className="inspector-empty"><Fingerprint size={27} /><p>Select a microorganism in the viewport to inspect its physiology and neural activity.</p></div>
          : error ? <p className="error-text" role="alert">{error}</p>
            : !detail ? <p className="muted">Reading organism…</p>
              : <>
                <div className="specimen-heading"><span className="eyebrow">Neural organism</span><h3>Organism #{detail.id}</h3></div>
                <Bar label="Energy" value={detail.energy / detail.body.capacity} text={`${detail.energy.toFixed(1)} / ${detail.body.capacity.toFixed(1)}`} />
                <Bar label="Health" value={detail.health} text={`${Math.round(detail.health * 100)}%`} color="#a78bfa" />
                <dl className="readouts">
                  <div><dt>Age</dt><dd>{(detail.age_ticks / (frame?.tick_hz ?? 30)).toFixed(1)} s</dd></div>
                  <div><dt>Food consumed</dt><dd>{detail.food_eaten}</dd></div>
                  <div><dt>Lifetime energy acquired / spent</dt><dd>{detail.acquired.toFixed(1)} / {detail.spent.toFixed(1)}</dd></div>
                  <div><dt>Offspring</dt><dd>{detail.offspring}</dd></div>
                  {detail.predator && <div><dt>Hits / attempts / kills</dt><dd>{detail.attack_hits} / {detail.attack_attempts} / {detail.kills}</dd></div>}
                  <div><dt>Parent</dt><dd>{detail.ancestry[0]?.parent_id ? `#${detail.ancestry[0].parent_id}` : "Founder"}</dd></div>
                  <div><dt>Ancestry depth</dt><dd>{detail.ancestry[0]?.depth ?? 0}</dd></div>
                  <div><dt>Biome</dt><dd>{biome?.name ?? "—"}</dd></div>
                  {biome && <div><dt>Temperature</dt><dd>{biome.temperature.toFixed(1)} °C</dd></div>}
                  <div><dt>Species</dt><dd>{detail.species_info?.name ?? "Unassigned"}</dd></div>
                  <div><dt>Role / health state</dt><dd>{detail.predator ? "Predator" : "Prey"} / {detail.infected ? "Infected" : "Clear"}</dd></div>
                  <div><dt>Origin</dt><dd>{detail.origin}</dd></div>
                </dl>
                <Button size="sm" variant="outline" aria-pressed={following} onClick={() => follow(!following)}><Crosshair size={14} />{following ? "Stop following" : "Follow creature"}</Button>
                <details className="nested-detail"><summary>Genome &amp; neural activity</summary>
                  {detail.genome && <NeuralGraph genome={detail.genome} activations={detail.activations} />}
                  <dl className="readouts">
                    {Object.entries(detail.genome?.traits ?? {}).map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value.toFixed(2)}×</dd></div>)}
                    <div><dt>Nodes</dt><dd>{detail.genome?.nodes.length ?? 0}</dd></div>
                    <div><dt>Active connections</dt><dd>{detail.genome?.connections.filter((edge) => edge.enabled).length ?? 0}</dd></div>
                  </dl>
                  {detail.last_observation && <><h4>Sensory inputs</h4><dl className="readouts">{Object.entries(detail.last_observation).map(([name, value]) => <div key={name}><dt>{name.replaceAll("_", " ")}</dt><dd>{value.toFixed(2)}</dd></div>)}</dl></>}
                  {detail.last_action && <><h4>Action outputs</h4><dl className="readouts">{Object.entries(detail.last_action).map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{typeof value === "boolean" ? value ? "Yes" : "No" : value.toFixed(2)}</dd></div>)}</dl></>}
                  {detail.activations && <><h4>Node activations</h4><dl className="readouts">{Object.entries(detail.activations).filter(([key]) => Number(key) >= 0).map(([key, value]) => <div key={key}><dt>Node {key}</dt><dd>{value.toFixed(3)}</dd></div>)}</dl></>}
                  {!detail.last_action && <p className="muted">Neural activity appears after the first simulation tick.</p>}
                </details>
                <details className="nested-detail">
                  <summary>Lineage · {detail.descendants?.total ?? 0} descendants</summary>
                  <p className="muted">{detail.ancestry.map((record) => `#${record.creature_id}`).join(" ← ")}</p>
                  {!!detail.descendants?.records.length && <ul className="lineage-branch">{detail.descendants.records.map((record) =>
                    <li key={record.creature_id}>#{record.parent_id} → #{record.creature_id} · {record.died_tick === null ? "Active" : `Died at tick ${record.died_tick}`}</li>
                  )}</ul>}
                  {(detail.descendants?.total ?? 0) > 48 && <p className="muted">Showing the first 48 recorded descendants.</p>}
                </details>
                <details className="nested-detail">
                  <summary>Creator interventions</summary>
                  <div className="inspector-actions">
                    <Button size="sm" variant="outline" disabled={!enabled} onClick={() => onCommand("clone", { creature_id: detail.id })}>Clone</Button>
                    <Button size="sm" variant="outline" disabled={!enabled || detail.infected} onClick={() => onCommand("infect", { creature_id: detail.id })}>Infect</Button>
                  </div>
                  <Button size="sm" variant="outline" disabled={!enabled || !detail.genome}
                    onClick={() => void saveCreatureGenome(detail.id, detail.epoch).then(() => {
                      setLibraryStatus({id: detail.id, text: "Genome saved to the champion library."});
                    }).catch((error) => setLibraryStatus({id: detail.id, text: error.message}))}>Save genome</Button>
                  {libraryStatus?.id === detail.id && <p className="muted" role="status">{libraryStatus.text}</p>}
                  {detail.genome?.version === 2 && <form className="creator-form" key={`${detail.epoch}-${detail.id}`}
                    onSubmit={(event) => {
                      event.preventDefault();
                      const values = new FormData(event.currentTarget);
                      onCommand("edit_traits", { creature_id: detail.id, armor: Number(values.get("armor")),
                        tolerance: Number(values.get("tolerance")) });
                    }}>
                    <label className="field-label">Armor<input name="armor" type="number" min="0.75" max="1.25" step="0.01"
                      defaultValue={detail.genome.traits.armor.toFixed(2)} required /></label>
                    <label className="field-label">Thermal tolerance<input name="tolerance" type="number" min="0.75" max="1.25" step="0.01"
                      defaultValue={detail.genome.traits.tolerance.toFixed(2)} required /></label>
                    <Button size="sm" variant="outline" disabled={!enabled}>Apply traits</Button>
                  </form>}
                </details>
              </>}
      </div>
    </details>
  );
}
