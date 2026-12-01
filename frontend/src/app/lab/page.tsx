"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { CircuitBoard, Download, FlaskConical, Pause, Play, Square, Trash2, Upload, Zap } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { ArenaFields, FitnessFields, Numeric } from "@/components/research/fields";
import { ArchiveActions, ResearchShell, RunPicker, RunStatus } from "@/components/research/shell";
import { Bars, Plot, Trend } from "@/components/research/charts";
import { Network } from "@/components/research/network";
import { activeStatus, useResearch } from "@/hooks/use-research";
import { artifact, championDownload, championEvaluations, championGenome, champions, deleteChampion, evaluateChampion, importChampion, operate, startLab, transferChampion } from "@/lib/research";
import { histogram, trainingControls } from "@/lib/research-math";
import { defaultLab, type Champion, type ChampionItem, type Evaluation, type LabSettings } from "@/types/research";
import { useWorld } from "@/store/world";

const parameters: { key: keyof LabSettings; label: string; min: number; max: number; step?: number; help?: string }[] = [
  {key: "population", label: "Population size", min: 4, max: 96},
  {key: "generations", label: "Generations", min: 1, max: 100},
  {key: "ticks", label: "Evaluation ticks", min: 10, max: 2400, help: "20 ticks per simulated second."},
  {key: "seed", label: "Training seed", min: 0, max: 2147483647},
  {key: "workers", label: "CPU workers", min: 1, max: 6},
  {key: "training_seeds", label: "Arenas per genome", min: 1, max: 4},
  {key: "weight_mutation", label: "Weight mutation", min: 0, max: 1, step: 0.01},
  {key: "node_mutation", label: "Node addition", min: 0, max: 1, step: 0.01},
  {key: "connection_mutation", label: "Connection addition", min: 0, max: 1, step: 0.01},
  {key: "trait_mutation", label: "Trait mutation", min: 0, max: 1, step: 0.01},
  {key: "crossover", label: "Crossover chance", min: 0, max: 1, step: 0.01},
  {key: "compatibility", label: "Species threshold", min: 0.3, max: 10, step: 0.1},
  {key: "elite", label: "Elites per species", min: 0, max: 4},
  {key: "patience", label: "Plateau patience", min: 0, max: 100},
  {key: "checkpoint_interval", label: "Archive interval", min: 1, max: 100},
];
const number = (value?: number | null, digits = 2) => value === undefined || value === null ? "—" : value.toFixed(digits);

export default function Lab() {
  const router = useRouter();
  const run = useResearch("lab");
  const [settings, setSettings] = useState(defaultLab);
  const [busy, setBusy] = useState(false);
  const [deleteModel, setDeleteModel] = useState<ChampionItem | null>(null);
  const [library, setLibrary] = useState<ChampionItem[]>([]);
  const [choice, selectChampion] = useState("");
  const [preview, setPreview] = useState<Champion | null>(null);
  const [evaluations, setEvaluations] = useState<Evaluation[]>([]);
  const state = run.state;
  const last = state?.history?.at(-1);
  const active = activeStatus(state?.status);
  const controls = trainingControls(state);
  const selected = choice || (state?.best ? state.id : "");
  const libraryItem = library.find((item) => item.id === selected);

  useEffect(() => {
    void champions().then(setLibrary).catch((error) => run.setError(error.message));
  }, [state?.status, state?.best?.id, run.setError]);
  useEffect(() => {
    if (!selected) return;
    const controller = new AbortController();
    if (selected !== state?.id) void championGenome(selected, controller.signal).then((genome) => {
      setPreview({id: selected, genome, fitness: libraryItem?.fitness ?? null, activations: []});
    }).catch((error) => { if (!controller.signal.aborted) run.setError(error.message); });
    void championEvaluations(selected, controller.signal).then(setEvaluations).catch(() => {});
    return () => controller.abort();
  }, [selected, state?.id, state?.status, libraryItem?.fitness, run.setError]);

  async function action(operation: () => Promise<void>) {
    run.setError(""); setBusy(true);
    try { await operation(); }
    catch (failure) { run.setError(failure instanceof Error ? failure.message : "Research request failed"); }
    finally { setBusy(false); }
  }
  function submit(event: FormEvent) {
    event.preventDefault();
    void action(async () => {
      const job = await startLab(settings); run.accept(job); run.select(job.id); selectChampion(""); await run.refresh();
    });
  }
  function control(operation: string) {
    if (!state) return;
    void action(async () => { run.accept(await operate("lab", state.id, operation)); });
  }
  const reference = selected === state?.id ? state?.best : preview?.id === selected ? preview : null;
  const tiles = [
    ["Generation", state ? `${state.generation} / ${(state.settings as LabSettings).generations}` : "—"],
    ["Best fitness", number(state?.best?.fitness)], ["Mean fitness", number(last?.mean)],
    ["Median fitness", number(last?.median)], ["Population", number(last?.population, 0)],
    ["Active species", number(last?.species, 0)], ["Mean links", number(last?.connections, 1)],
    ["Episodes/s", number(state?.throughput, 1)], ["Elapsed", state ? number(state.elapsed, 1) + " s" : "—"],
  ];

  return <ResearchShell kind="lab">
    <div className="research-layout">
      <aside className="research-sidebar">
        <section className="research-panel run-picker"><RunPicker rows={run.archive} id={run.id} select={(id) => {run.select(id); selectChampion("");}} />
          <ArchiveActions<LabSettings> kind="lab" state={state} load={setSettings} error={run.setError}
            removed={() => { run.select(""); selectChampion(""); void run.refresh(); void champions().then(setLibrary).catch((failure) => run.setError(failure.message)); }} />
        </section>
        <form className="research-panel research-form" onSubmit={submit}>
          <div className="panel-heading"><h2>Training settings</h2><span>NEAT · CPU</span></div>
          <label className="research-field"><span>Run name</span>
            <input aria-label="Run name" maxLength={80} required value={settings.name} onChange={(event) => setSettings({...settings, name: event.target.value})} />
          </label>
          <label className="research-field"><span>Genome schema</span>
            <select aria-label="Genome schema" value={settings.genome_version} onChange={(event) => {
              const version = Number(event.target.value) as 1 | 2;
              setSettings({...settings, genome_version: version, arena: version === 1
                ? {...settings.arena, layout: "legacy", predators: 0, stress: 0, communication: false, focal: "prey"}
                : {...defaultLab.arena, population: settings.arena.population}});
            }}><option value="2">Version 2 · ecosystem</option><option value="1">Version 1 · legacy</option></select>
          </label>
          <div className="research-fields">{parameters.slice(0, 6).map((field) =>
            <Numeric {...field} key={field.key} value={settings[field.key] as number}
              change={(value) => setSettings({...settings, [field.key]: value})} />)}</div>
          <details className="research-disclosure"><summary>Evolution and early stopping</summary>
            <p className="subtle">Lower compatibility thresholds split the population more readily. Zero patience disables plateau stopping.</p>
            <div className="research-fields">{parameters.slice(6).map((field) =>
              <Numeric {...field} key={field.key} value={settings[field.key] as number}
                change={(value) => setSettings({...settings, [field.key]: value})} />)}
              <label className="research-field"><span>Fitness target</span><input type="number" min="0" max="700" step="0.01"
                aria-label="Fitness target" placeholder="Optional" value={settings.target ?? ""}
                onChange={(event) => setSettings({...settings, target: event.target.value ? Number(event.target.value) : null})} /></label>
            </div>
          </details>
          <details className="research-disclosure"><summary>Arena and ecological pressure</summary><ArenaFields arena={settings.arena}
            version={settings.genome_version} change={(arena) => setSettings({...settings, arena})} /></details>
          <details className="research-disclosure"><summary>Fitness weights</summary>
            <p className="subtle">Weights multiply bounded per-episode components. Signal frequency carries no fitness reward.</p>
            <FitnessFields fitness={settings.fitness} change={(fitness) => setSettings({...settings, fitness})} />
          </details>
          <Button disabled={busy || active}><Zap size={15} />Start training</Button>
        </form>
        <section className="research-panel research-form">
          <div className="panel-heading"><h2>Champion library</h2><CircuitBoard size={17} /></div>
          <label className="research-field"><span>Selected champion</span><select aria-label="Selected champion" value={selected}
            onChange={(event) => selectChampion(event.target.value)}>
            <option value="">Select a genome</option>
            {state?.best && !library.some((item) => item.id === state.id) && <option value={state.id}>{state.name}</option>}
            {library.map((item) => <option key={item.id} value={item.id}>{item.name} · v{item.version}</option>)}
          </select></label>
          <div className="research-actions">
            <label className="button button-outline button-sm file-button"><Upload size={13} />Import genome
              <input type="file" accept=".json,application/json" aria-label="Import genome" onChange={(event) => {
                const file = event.target.files?.[0]; event.target.value = "";
                if (!file) return;
                void action(async () => {
                  if (file.size > 262144) throw new Error("Genome files are limited to 256 KiB.");
                  const item = await importChampion(file.name.replace(/\.json$/i, "").slice(0, 80), JSON.parse(await file.text()));
                  setLibrary(await champions()); selectChampion(item.id);
                });
              }} /></label>
            {selected && <Button asChild size="sm" variant="outline"><a href={championDownload(selected)}><Download size={13} />Export genome</a></Button>}
            {libraryItem?.source === "import" && <Button size="sm" variant="outline" disabled={busy}
              onClick={() => setDeleteModel(libraryItem)}><Trash2 size={13} />Delete stored genome</Button>}
            {deleteModel && <Dialog title="Delete stored genome?" description={`Remove “${deleteModel.name}” from the local genome library?`}
              onClose={() => { if (!busy) setDeleteModel(null); }}>
              <Button size="sm" variant="outline" disabled={busy} onClick={() => void action(async () => {
                await deleteChampion(deleteModel.id);
                selectChampion(""); setDeleteModel(null); setLibrary(await champions());
              })}>Confirm genome deletion</Button>
            </Dialog>}
          </div>
          <Button size="sm" variant="outline" disabled={!selected || busy} onClick={() => void action(async () => {
            const transfer = await transferChampion(selected); useWorld.getState().accept(transfer.frame);
            useWorld.getState().select(transfer.id); router.push("/world");
          })}>Transfer to Living World</Button>
          <Button size="sm" variant="outline" disabled={!selected || busy || active} onClick={() => void action(async () => {
            const job = await evaluateChampion(selected); router.push(`/experiments?job=${job.id}`);
          })}><FlaskConical size={14} />Evaluate selected champion</Button>
          {selected && evaluations.length > 0 && <div className="lab-history"><h3>Evaluation history</h3>{evaluations.map((item, index) =>
            <div key={item.id + index}><span>{item.name}</span><strong>{number(item.metrics.fitness?.mean)} · n={item.metrics.fitness?.n}</strong></div>)}</div>}
        </section>
      </aside>
      <div className="research-content">
        {(run.error || state?.error) && <p className="research-error" role="alert">{run.error || state?.error}</p>}
        <section className="research-panel research-monitor">
          <div className="panel-heading"><div><h2>{state?.name ?? "Training monitor"}</h2><RunStatus state={state} connected={run.connected} /></div>
            {state && <div className="research-actions">
              {controls.pause && <Button variant="outline" size="sm" disabled={busy} onClick={() => control("pause")}><Pause size={14} />Pause</Button>}
              {controls.resume
                && <Button size="sm" disabled={busy} onClick={() => control("resume")}><Play size={14} />Resume</Button>}
              {controls.stop && <Button variant="outline" size="sm" disabled={busy || state.status === "stopping"} onClick={() => control("stop")}><Square size={14} />Stop</Button>}
            </div>}
          </div>
          {active && state && state.total > 0 && <progress aria-label="Training progress" value={state.completed} max={state.total} />}
          <div className="research-tiles">{tiles.map(([label, value]) => <div key={label}><span>{label}</span><strong>{value}</strong></div>)}</div>
          {state?.termination && <p className="subtle">Stopped at the {state.termination}.</p>}
          {state && <details className="research-disclosure"><summary>Recorded configuration</summary>
            <dl className="readouts">
              <div><dt>Training seed</dt><dd>{(state.settings as LabSettings).seed}</dd></div>
              <div><dt>Genome schema</dt><dd>v{(state.settings as LabSettings).genome_version}</dd></div>
              <div><dt>Environment</dt><dd>{(state.settings as LabSettings).arena.layout}</dd></div>
              <div><dt>CPU workers</dt><dd>{(state.settings as LabSettings).workers}</dd></div>
              {state.training_seconds !== undefined && <div><dt>Time through last training generation</dt><dd>{number(state.training_seconds, 1)} s</dd></div>}
              {state.training_seeds && <div><dt>Training arenas</dt><dd>{state.training_seeds.join(", ")}</dd></div>}
              {state.heldout_seeds && <div><dt>Held-out arenas</dt><dd>{state.heldout_seeds.join(", ")}</dd></div>}
            </dl></details>}
        </section>
        {!last && <div className="research-empty"><CircuitBoard size={30} /><h2>No recorded generations</h2>
          <p>Start a run or choose a completed run to inspect its measurements.</p></div>}
        {!!state?.history?.length && last && <>
          <div className="research-grid">
            <Plot title="Fitness progression"><Trend data={state.history} series={[{key: "best", label: "Best"}, {key: "mean", label: "Mean"}, {key: "median", label: "Median"}]} /></Plot>
            <Plot title={`Fitness spread · generation ${last.generation}`}><Bars data={histogram(last.distribution)} x="score" keys={[{key: "count", label: "Genomes"}]} /></Plot>
            <Plot title="Species diversity"><Trend data={state.history} series={[{key: "species", label: "Active species"}]} /></Plot>
            <Plot title="Network complexity"><Trend data={state.history} series={[{key: "nodes", label: "Nodes"}, {key: "connections", label: "Enabled links"}]} /></Plot>
            <Plot title="Survival and food acquisition"><Trend data={state.history} series={[{key: "survived", label: "Survival fraction"}, {key: "food", label: "Food per focal"}]} /></Plot>
            <Plot title="Reproduction and predation"><Trend data={state.history} series={[{key: "offspring", label: "Offspring"}, {key: "kills", label: "Kills"}]} /></Plot>
            {state.settings && (state.settings as LabSettings).genome_version === 2 &&
              <Plot title="Chemical emission activity"><Trend data={state.history} series={[{key: "emissions", label: "Emitting ticks per focal"}]} /></Plot>}
          </div>
          {state.summary && <section className="research-panel">
            <div className="panel-heading"><h2>Held-out assessment</h2><Button asChild size="sm" variant="outline">
              <a href={artifact("lab", state.id, "results?download=true")}><Download size={14} />Results JSON</a></Button></div>
            <div className="research-table-wrap"><table className="research-table"><thead><tr><th>Policy</th><th>n</th><th>Mean fitness</th><th>Survival</th><th>Food</th></tr></thead>
              <tbody>{state.summary.map((row) => <tr key={row.label}><th>{row.label}</th><td>{row.metrics.fitness.n}</td>
                <td>{number(row.metrics.fitness.mean)}</td><td>{number(row.metrics.survived.mean === null ? null : row.metrics.survived.mean * 100)}%</td>
                <td>{number(row.metrics.food.mean)}</td></tr>)}</tbody></table></div>
          </section>}
        </>}
        {(state?.initial || reference) && <div className="research-grid">
          {state?.initial && <Network key={"initial-" + state.id} title="Initial network" record={state.initial} />}
          {reference && <Network key={`${selected}-${reference.id}`} title={selected === state?.id ? "Best evolved network" : "Selected champion"} record={reference} />}
        </div>}
      </div>
    </div>
  </ResearchShell>;
}
