"use client";

import { useEffect, useState, type FormEvent } from "react";
import { Download, FlaskConical, Plus, Square, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ArenaFields, FitnessFields, Numeric } from "@/components/research/fields";
import { ArchiveActions, ResearchShell, RunPicker, RunStatus } from "@/components/research/shell";
import { Bars, Plot, Trend } from "@/components/research/charts";
import { BranchComparison } from "@/components/research/branches";
import { useResearch, activeStatus } from "@/hooks/use-research";
import { artifact, champions, operate, result, startExperiment } from "@/lib/research";
import { parseSeeds, trajectories } from "@/lib/research-math";
import { defaultArena, defaultFitness, type Arena, type Arm, type ChampionItem, type ExperimentSettings, type Results, type Trial } from "@/types/research";

const labels: Record<string, string> = {
  fitness: "Fitness", survived: "Survival rate", food: "Food acquisition", efficiency: "Energy efficiency",
  population: "Final population", species: "Final species diversity", offspring: "Offspring per focal",
  kills: "Predation kills", attack_attempts: "Attack attempts", attack_hits: "Attack hits",
  adaptation: "Healthy stress exposure", emissions: "Emitting ticks",
};
const initialArms: Arm[] = [
  { label: "Random", policy: "random", champion: null, arena: defaultArena },
  { label: "Rule-based", policy: "rule", champion: null, arena: defaultArena },
];
const fmt = (value: number | null | undefined) => value === null || value === undefined ? "—" : value.toFixed(3);
const arenaKeys = Object.keys(defaultArena) as (keyof Arena)[];

function readMetric(row: Trial | undefined, key: string) {
  if (!row) return null;
  if (key === "adaptation") return row.components.adaptation;
  const reading = row[key as keyof Trial];
  return typeof reading === "boolean" ? Number(reading) : typeof reading === "number" ? reading : null;
}

export default function Experiments() {
  const run = useResearch("experiments");
  const [name, setName] = useState("Matched ecosystem comparison");
  const [seeds, setSeeds] = useState("2010127, 2010241, 2010323, 2010367, 2010521, 2010623");
  const [ticks, setTicks] = useState(240);
  const [workers, setWorkers] = useState(2);
  const [fitness, setFitness] = useState(defaultFitness);
  const [arms, setArms] = useState(initialArms);
  const [models, setModels] = useState<ChampionItem[]>([]);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState<{ id: string; data: Results } | null>(null);
  const [metric, setMetric] = useState("fitness");
  const [trajectory, setTrajectory] = useState<"population" | "species" | "births" | "predation">("population");
  const state = run.state;
  const current = saved?.id === state?.id ? saved?.data : null;
  const active = activeStatus(state?.status);

  useEffect(() => { void champions().then(setModels).catch((failure) => run.setError(failure.message)); }, [run.setError]);
  useEffect(() => {
    if (!state || state.status !== "completed") return;
    const controller = new AbortController();
    void result("experiments", state.id, controller.signal).then((data) => setSaved({ id: state.id, data })).catch((failure) => {
      if (!controller.signal.aborted) run.setError(failure.message);
    });
    return () => controller.abort();
  }, [state?.id, state?.status, run.setError]);

  function edit(index: number, patch: Partial<Arm>) {
    setArms((list) => list.map((arm, position) => index === position ? {...arm, ...patch} : arm));
  }
  function addArm(from: Arm) {
    setArms((prior) => [...prior, { ...from, label: `Arm ${Math.max(prior.length + 1, ...prior.map((arm) =>
      /^Arm \d+$/.test(arm.label) ? Number(arm.label.slice(4)) + 1 : 0))}` }]);
  }
  async function submit(event: FormEvent) {
    event.preventDefault();
    run.setError(""); setBusy(true);
    try {
      const job = await startExperiment({ name, ticks, workers, arms, fitness, seeds: parseSeeds(seeds) });
      run.accept(job); run.select(job.id); await run.refresh();
    } catch (failure) {
      run.setError(failure instanceof Error ? failure.message : "Could not start the experiment");
    } finally { setBusy(false); }
  }

  const box = current?.arms[0]?.rows.map((row) => ({ seed: String(row.seed) })) ?? [];
  const distributions = box.map(({ seed }) => ({
    seed, ...Object.fromEntries(current!.arms.map((arm, index) =>
      [`arm_${index}`, readMetric(arm.rows.find((row) => String(row.seed) === seed), metric)])),
  }));
  const recordedSettings = current?.settings as ExperimentSettings | undefined;
  const series = current?.arms.map((arm, index) => ({ key: `arm_${index}`, label: arm.label })) ?? [];
  const analysisMetric = labels[metric] ?? metric;

  return <ResearchShell kind="experiments">
    <div className="research-layout">
      <aside className="research-sidebar">
        <section className="research-panel run-picker"><RunPicker rows={run.archive} id={run.id} select={run.select} />
          <ArchiveActions<ExperimentSettings> kind="experiments" state={state} error={run.setError}
            removed={() => { run.select(""); void run.refresh(); }} load={(config) => {
              setName(config.name); setSeeds(config.seeds.join(", ")); setTicks(config.ticks);
              setWorkers(config.workers); setFitness(config.fitness); setArms(config.arms);
            }} /></section>
        <form className="research-panel research-form" onSubmit={submit}>
          <div className="panel-heading"><h2>Experiment design</h2><span>Matched seeds</span></div>
          <label className="research-field"><span>Experiment name</span><input required maxLength={80} aria-label="Experiment name"
            value={name} onChange={(event) => setName(event.target.value)} /></label>
          <label className="research-field"><span>Evaluation seeds</span><textarea aria-label="Evaluation seeds" rows={2}
            value={seeds} onChange={(event) => setSeeds(event.target.value)} required /></label>
          <div className="research-fields">
            <Numeric label="Evaluation ticks" value={ticks} min={10} max={2400} change={setTicks} />
            <Numeric label="CPU workers" value={workers} min={1} max={6} change={setWorkers} />
          </div>
          <p className="subtle">Every arm uses the same seed list. Duplicate an arm to change a single factor.</p>
          {arms.map((arm, index) => <details key={index} className="research-disclosure experiment-arm">
            <summary>{arm.label || `Arm ${index + 1}`}</summary>
            <div className="research-fields">
              <label className="research-field"><span>Arm label</span><input aria-label={`Arm ${index + 1} label`} value={arm.label} maxLength={60} required
                onChange={(event) => edit(index, {label: event.target.value})} /></label>
              <label className="research-field"><span>Policy</span><select aria-label={`Arm ${index + 1} policy`} value={arm.policy}
                onChange={(event) => {
                  const policy = event.target.value as Arm["policy"];
                  edit(index, {policy, champion: policy === "evolved" ? models[0]?.id ?? null : null});
                }}>
                <option value="random">Random baseline</option><option value="rule">Rule-based baseline</option><option value="evolved">Evolved</option>
              </select></label>
            </div>
            {arm.policy === "evolved" && <label className="research-field"><span>Champion</span>
              <select aria-label={`Arm ${index + 1} champion`} value={arm.champion ?? ""} required
                onChange={(event) => edit(index, {champion: event.target.value || null})}>
                <option value="">Select a validated genome</option>
                {models.map((model) => <option key={model.id} value={model.id}>{model.name} · v{model.version}</option>)}
              </select></label>}
            <ArenaFields arena={arm.arena} change={(arena) => edit(index, {arena})} prefix={`Arm ${index + 1} `} />
            <div className="research-actions">
              <Button type="button" variant="outline" size="sm" disabled={arms.length >= 8} onClick={() => addArm(arm)}>Duplicate arm</Button>
              <Button type="button" variant="ghost" size="sm" disabled={arms.length <= 2}
                onClick={() => setArms((prior) => prior.filter((_, position) => position !== index))}><Trash2 size={13} />Remove</Button>
            </div>
          </details>)}
          <Button type="button" variant="outline" size="sm" disabled={arms.length >= 8}
            onClick={() => addArm({label: "", policy: models.length ? "evolved" : "random", champion: models[0]?.id ?? null, arena: defaultArena})}>
            <Plus size={15} />Add arm
          </Button>
          <details className="research-disclosure"><summary>Common fitness weights</summary>
            <FitnessFields fitness={fitness} change={setFitness} />
          </details>
          <Button disabled={busy || active}><FlaskConical size={15} />Run experiment</Button>
        </form>
      </aside>
      <div className="research-content">
        <BranchComparison />
        {(run.error || state?.error) && <p className="research-error" role="alert">{run.error || state?.error}</p>}
        <section className="research-panel research-monitor">
          <div className="panel-heading"><div><h2>{state?.name ?? "Experiment monitor"}</h2><RunStatus state={state} connected={run.connected} /></div>
            {active && state && <Button variant="outline" size="sm" disabled={state.status === "stopping"}
              onClick={() => void operate("experiments", state.id, "stop").then(run.accept).catch((failure) => run.setError(failure.message))}><Square size={14} />Stop</Button>}
            {current && state && <div className="research-actions">
              <Button asChild size="sm" variant="outline"><a href={artifact("experiments", state.id, "csv")}><Download size={14} />CSV</a></Button>
              <Button asChild size="sm" variant="outline"><a href={artifact("experiments", state.id, "results?download=true")}><Download size={14} />JSON</a></Button>
            </div>}
          </div>
          {active && state && state.total > 0 && <progress aria-label="Experiment progress" value={state.completed} max={state.total} />}
          {recordedSettings && <div className="research-tiles experiment-tiles">
            <div><span>Arms</span><strong>{recordedSettings.arms.length}</strong></div>
            <div><span>Matched seeds</span><strong>{recordedSettings.seeds.length}</strong></div>
            <div><span>Evaluation duration</span><strong>{recordedSettings.ticks} ticks</strong></div>
            <div><span>Elapsed</span><strong>{fmt(current?.elapsed)} s</strong></div>
          </div>}
        </section>
        {!current ? <div className="research-empty"><FlaskConical size={30} /><h2>No comparison loaded</h2>
          <p>Configure matched arms, or select a recorded experiment from the run history.</p></div> : <>
          <div className="research-grid">
            <Plot title={`${analysisMetric} across matched seeds`}>
              <select className="chart-select" aria-label="Comparison measure" value={metric} onChange={(event) => setMetric(event.target.value)}>
                {Object.entries(labels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
              </select>
              <Bars data={distributions} x="seed" keys={series} />
            </Plot>
            <Plot title="Colony trajectories">
              <select aria-label="Trajectory metric" className="chart-select" value={trajectory}
                onChange={(event) => setTrajectory(event.target.value as typeof trajectory)}>
                <option value="population">Population</option><option value="species">Species diversity</option>
                <option value="births">Reproduction</option><option value="predation">Predation</option>
              </select>
              <Trend data={trajectories(current.arms, trajectory)} series={series} x="tick" />
            </Plot>
          </div>
          <section className="research-panel">
            <div className="panel-heading"><h2>Outcome statistics</h2>
              <select aria-label="Outcome metric" className="chart-select" value={metric} onChange={(event) => setMetric(event.target.value)}>
                {Object.entries(labels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
              </select>
            </div>
            <div className="research-table-wrap"><table className="research-table">
              <thead><tr><th>Arm</th><th>n</th><th>{analysisMetric} mean</th><th>Median</th><th>SD</th><th>95% interval</th></tr></thead>
              <tbody>{current.summary.map((arm) => {
                const stats = arm.metrics[metric];
                return <tr key={arm.label}><th>{arm.label}</th><td>{stats?.n ?? "—"}</td><td>{fmt(stats?.mean)}</td>
                  <td>{fmt(stats?.median)}</td><td>{fmt(stats?.sd)}</td><td>{stats?.ci95?.map(fmt).join(" to ") ?? "—"}</td></tr>;
              })}</tbody></table></div>
            <p className="subtle">Intervals use a seeded bootstrap across evaluation seeds. Small samples can give unstable intervals.</p>
          </section>
          <section className="research-panel">
            <div className="panel-heading"><h2>Paired fitness differences</h2><span>Relative to {current.arms[0].label}</span></div>
            <div className="research-table-wrap"><table className="research-table"><thead><tr><th>Arm</th><th>Pairs</th><th>Mean difference</th><th>95% interval</th></tr></thead>
              <tbody>{current.summary.slice(1).map((arm) => <tr key={arm.label}><th>{arm.label}</th><td>{arm.paired_fitness_delta.n}</td>
                <td>{fmt(arm.paired_fitness_delta.mean)}</td><td>{arm.paired_fitness_delta.ci95?.map(fmt).join(" to ") ?? "—"}</td></tr>)}</tbody>
            </table></div>
          </section>
          {recordedSettings && <section className="research-panel"><div className="panel-heading"><h2>Recorded conditions</h2></div>
            <p className="subtle">Evaluation seeds {recordedSettings.seeds.join(", ")}</p>
            <div className="research-grid conditions-grid">{recordedSettings.arms.map((arm, index) => <div key={arm.label} className="research-condition">
              <h3>{arm.label}</h3><p>{arm.policy}{arm.champion && ` · ${arm.champion}`}</p>
              <dl className="readouts">{arenaKeys.filter((key) => !index || arm.arena[key] !== recordedSettings.arms[0].arena[key])
                .map((key) => <div key={key}><dt>{key}</dt><dd>{String(arm.arena[key])}</dd></div>)}</dl>
            </div>)}</div>
          </section>}
        </>}
      </div>
    </div>
  </ResearchShell>;
}
