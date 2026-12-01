"use client";

import { useEffect, useState, type FormEvent, type RefObject } from "react";
import Link from "next/link";
import { ArchiveRestore, Copy, Download, GitCompareArrows, Pencil, Trash2, Upload } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { API, deleteWorld, duplicateWorld, importWorld, renameWorld, savedWorlds } from "@/lib/api";
import type { Preset, SavedWorld } from "@/types/world";

function date(value: string) {
  return new Date(value).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export function SavedWorlds({ presets, section, resume }: {
  presets: Preset[];
  section: RefObject<HTMLElement | null>;
  resume: (id: string) => Promise<void>;
}) {
  const [rows, setRows] = useState<SavedWorld[] | null>(null);
  const [pending, setPending] = useState<{ row: SavedWorld; action: "rename" | "delete" } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    void savedWorlds(controller.signal).then(setRows).catch((failure) => {
      if (!controller.signal.aborted) setError(failure.message);
    });
    return () => controller.abort();
  }, [attempt]);

  async function action(operation: () => Promise<unknown>, refresh = true) {
    setBusy(true);
    setError("");
    try {
      await operation();
      if (refresh) setRows(await savedWorlds());
      setPending(null);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "The library action failed.");
    } finally {
      setBusy(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!pending) return;
    const name = String(new FormData(event.currentTarget).get("name") ?? "");
    void action(() => pending.action === "rename" ? renameWorld(pending.row.id, name) : deleteWorld(pending.row.id));
  }

  return <section className="library-config library-recent" ref={section} aria-labelledby="saved-worlds">
    <div className="section-heading">
      <div><p className="eyebrow">Local snapshots</p><h2 id="saved-worlds" tabIndex={-1}>Recent saved worlds</h2></div>
      <label className="button button-outline button-sm file-button"><Upload size={14} />Import world
        <input type="file" accept="application/json,.json" aria-label="Import world" disabled={busy} onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) void action(() => importWorld(file));
          event.target.value = "";
        }} />
      </label>
    </div>
    {error && !pending && <p className="error-text" role="alert">{error} {rows === null &&
      <Button size="sm" variant="outline" onClick={() => { setError(""); setAttempt(attempt + 1); }}>Retry</Button>}</p>}
    {rows === null && !error && <p className="muted" role="status">Loading saved worlds…</p>}
    {rows?.length === 0 && <p className="library-empty">Saved ecosystems appear here after your first manual save or autosave.</p>}
    {rows?.length ? <div className="saved-grid">{rows.map((row) => <article key={row.id} className="saved-card">
      <div>
        <p className="eyebrow">{presets.find((preset) => preset.id === row.preset)?.name ?? row.preset}</p>
        <h3>{row.name}</h3>
        <p className="muted">{row.population} organisms · {row.elapsed.toFixed(1)} s simulated</p>
        <p className="saved-dates">Created {date(row.created)}<br />Modified {date(row.modified)}</p>
      </div>
      <div className="research-actions">
        <Button size="sm" disabled={busy} onClick={() => void action(() => resume(row.id), false)}><ArchiveRestore size={14} />Resume</Button>
        <Button size="sm" variant="outline" disabled={busy} onClick={() => setPending({ row, action: "rename" })}><Pencil size={14} />Rename</Button>
        <Button size="sm" variant="outline" disabled={busy} onClick={() => void action(() => duplicateWorld(row.id))}><Copy size={14} />Duplicate</Button>
        <Button asChild size="sm" variant="outline"><a href={API + "/api/worlds/" + row.id + "/export"}><Download size={14} />Export</a></Button>
        <Button asChild size="sm" variant="outline"><Link href={"/experiments?world=" + row.id}><GitCompareArrows size={14} />Compare</Link></Button>
        <Button size="sm" variant="outline" disabled={busy} onClick={() => setPending({ row, action: "delete" })}><Trash2 size={14} />Delete</Button>
      </div>
    </article>)}</div> : null}
    {pending && <Dialog title={pending.action === "rename" ? "Rename world" : "Delete saved world?"}
      description={pending.action === "rename" ? "This changes the label on the saved world." :
        `Delete “${pending.row.name}” and all its local snapshots?`}
      onClose={() => { if (!busy) { setPending(null); setError(""); } }}>
      <form className="library-dialog" onSubmit={submit}>
        {pending.action === "rename" && <label>World name<input name="name" defaultValue={pending.row.name} required maxLength={80} /></label>}
        {error && <p className="error-text" role="alert">{error}</p>}
        <Button disabled={busy} variant={pending.action === "delete" ? "outline" : "default"} className="dialog-submit">
          {pending.action === "delete" ? "Delete world" : "Save name"}
        </Button>
      </form>
    </Dialog>}
  </section>;
}
