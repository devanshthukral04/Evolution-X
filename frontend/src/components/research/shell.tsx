"use client";
import { useEffect, useState, type ReactNode } from "react";
import { Download, FlaskConical, Microscope, Trash2, Upload } from "lucide-react";
import { Header } from "@/components/layout/header";
import { PreferencesDialog } from "@/components/layout/preferences";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { activeStatus } from "@/hooks/use-research";
import { artifact, deleteRun, validateConfiguration } from "@/lib/research";
import { usePreferences } from "@/store/world";
import type { ExperimentSettings, Job, JobItem, LabSettings, ResearchKind } from "@/types/research";

export function ResearchShell({ kind, children }: { kind: ResearchKind; children: ReactNode }) {
  const [settings, setSettings] = useState(false);
  useEffect(() => { void usePreferences.persist.rehydrate(); }, []);
  const lab = kind === "lab";
  const Icon = lab ? Microscope : FlaskConical;
  return <>
    <Header active={kind} settings={() => setSettings(true)} />
    <main className="research-shell">
      <div className="research-heading">
        <span className="research-heading-icon"><Icon size={23} /></span>
        <div><h1>{lab ? "Training Lab" : "Experiments"}</h1>
          <p>{lab ? "Evolve and inspect neural controllers." : "Compare policies and environments under matched seeds."}</p>
        </div>
      </div>
      {children}
    </main>
    {settings && <PreferencesDialog onClose={() => setSettings(false)} />}
  </>;
}

export function RunPicker({ rows, id, select }: { rows: JobItem[]; id: string; select: (id: string) => void }) {
  return <label className="research-field"><span>Run history</span><select aria-label="Run history" value={rows.some((row) => row.id === id) ? id : ""}
    onChange={(event) => select(event.target.value)}>
    <option value="">Select a run</option>
    {rows.map((row) => <option key={row.id} value={row.id}>{row.name} · {row.status}</option>)}
  </select></label>;
}

export function ArchiveActions<T extends ExperimentSettings | LabSettings>({ kind, state, load, removed, error }: {
  kind: ResearchKind; state: Job | null; load: (config: T) => void; removed: () => void; error: (text: string) => void;
}) {
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);

  async function importFile(file: File) {
    try {
      if (file.size > 10_000_000) throw new Error("Configuration files must be smaller than 10 MB.");
      load(await validateConfiguration<T>(kind, JSON.parse(await file.text())));
      error("");
    } catch (failure) { error(failure instanceof Error ? failure.message : "Could not import the configuration."); }
  }

  async function remove() {
    if (!state) return;
    setBusy(true);
    try { await deleteRun(kind, state.id); setConfirm(false); removed(); }
    catch (failure) { setConfirm(false); error(failure instanceof Error ? failure.message : "Could not delete the run."); }
    finally { setBusy(false); }
  }

  return <div className="research-actions archive-actions">
    <label className="button button-outline button-sm file-button"><Upload size={13} />Import configuration
      <input type="file" accept=".json,application/json" aria-label="Import configuration" onChange={(event) => {
        const file = event.target.files?.[0];
        if (file) void importFile(file);
        event.target.value = "";
      }} />
    </label>
    {state && <>
      <Button asChild size="sm" variant="outline"><a href={artifact(kind, state.id, "configuration")}><Download size={13} />Export configuration</a></Button>
      <Button size="sm" variant="outline" disabled={activeStatus(state.status)} onClick={() => setConfirm(true)}><Trash2 size={13} />Delete run</Button>
    </>}
    {confirm && state && <Dialog title="Delete research run?" description={`Delete the local artifacts for “${state.name}”? Export any records you want to retain first.`}
      onClose={() => { if (!busy) setConfirm(false); }}>
      <Button size="sm" variant="outline" disabled={busy} onClick={() => void remove()}>Delete archived run</Button>
    </Dialog>}
  </div>;
}

export function RunStatus({ state, connected }: { state: Job | null; connected: boolean }) {
  if (!state) return null;
  return <div className="run-status">
    <span className={`run-state state-${state.status}`}><span />{state.status}</span>
    <span>{state.phase.replaceAll("-", " ")}{state.total > 0 && ` · ${state.completed}/${state.total}`}</span>
    <span className="run-link-state">{state.status === "completed" ? "Archived" : connected ? "Live stream" : "Reconnecting"}</span>
  </div>;
}
