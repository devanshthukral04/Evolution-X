"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { motion, useReducedMotion } from "framer-motion";
import { ArchiveRestore, Beaker, FlaskConical, Hexagon, Lock, Plus, Settings2, Zap } from "lucide-react";
import { Header } from "@/components/layout/header";
import { PreferencesDialog } from "@/components/layout/preferences";
import { SavedWorlds } from "@/components/layout/saved-worlds";
import { SpecimenArt } from "@/components/layout/specimen-art";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { catalog, createWorld, resumeWorld } from "@/lib/api";
import { usePreferences, useWorld } from "@/store/world";
import type { Preset, WorldRequest } from "@/types/world";

export default function Home() {
  const router = useRouter();
  const section = useRef<HTMLElement>(null);
  const recent = useRef<HTMLElement>(null);
  const [presets, setPresets] = useState<Preset[]>([]);
  const [champion, setChampion] = useState(false);
  const [selected, setSelected] = useState<Preset | null>(null);
  const [settings, setSettings] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [catalogError, setCatalogError] = useState("");
  const [reload, setReload] = useState(0);
  const reduced = usePreferences((state) => state.reduced);
  const systemReduced = useReducedMotion();
  useEffect(() => { void usePreferences.persist.rehydrate(); }, []);
  useEffect(() => {
    const controller = new AbortController();
    void catalog(controller.signal).then((data) => {
      setPresets(data.presets);
      setChampion(data.champion_available);
      setCatalogError("");
    }).catch(() => { if (!controller.signal.aborted) setCatalogError("The simulation server is unavailable."); });
    return () => controller.abort();
  }, [reload]);

  async function launch(request: WorldRequest) {
    const active = useWorld.getState().frame;
    if (active?.persistence?.dirty &&
      !window.confirm("Replace the active ecosystem with unsaved changes?")) return;
    setBusy(true);
    setError("");
    try {
      const frame = await createWorld(request);
      useWorld.getState().accept(frame);
      router.push("/world");
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not initialize the world.");
      setBusy(false);
    }
  }

  function configure(preset: Preset) {
    setError("");
    setSelected(preset);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected) return;
    const data = new FormData(event.currentTarget);
    void launch({
      preset: selected.id, seed: Number(data.get("seed")), population: Number(data.get("population")),
      food: Number(data.get("food")), regeneration: Number(data.get("regeneration")),
      metabolism: Number(data.get("metabolism")), stock: data.get("stock") as WorldRequest["stock"],
      predators: Number(data.get("predators")) / 100,
      name: String(data.get("name")), extinction: data.get("extinction") as WorldRequest["extinction"],
      ...(selected.id === "custom" && { drag: Number(data.get("drag")), biome: String(data.get("biome")) || null,
        reproduction: data.has("reproduction"), communication: data.has("communication") }),
    });
  }

  return (
    <>
      <Header active="library" settings={() => setSettings(true)} />
      <main className="library-shell">
        <section className="library-hero">
          <SpecimenArt hero />
          <div className="hero-tint" />
          <motion.div className="hero-content" initial={reduced || systemReduced ? false : { opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>
            <p className="eyebrow"><Hexagon size={13} /> Neuroevolution research console</p>
            <h1>Evolution<span>X</span></h1>
            <p className="tagline">Intelligence evolves. Life adapts.</p>
            <p className="hero-copy">Initialize an ecosystem and observe neural organisms adapt in real time.</p>
            <div className="hero-actions">
              <Button disabled={busy || !presets.length} onClick={() => void launch({ preset: "genesis" })}><Zap size={17} /> Quick Start</Button>
              <Button variant="outline" disabled={!presets.length || busy} onClick={() => {
                section.current?.scrollIntoView({ behavior: reduced ? "instant" : "smooth", block: "nearest" });
                document.getElementById("preset-genesis")?.focus({ preventScroll: true });
              }}><Plus size={18} /> Create New World</Button>
            </div>
            {error && !selected && <p className="error-text" role="alert">{error}</p>}
          </motion.div>
          <span className="art-caption"><span /> Procedural specimen study</span>
        </section>
        <section className="library-config" ref={section} aria-labelledby="configurations">
          <div className="section-heading"><div><p className="eyebrow">World library</p><h2 id="configurations">Environment configurations</h2></div><span className="section-note">Select a configuration to initialize</span></div>
          {catalogError ? <p className="error-text" role="alert">{catalogError} <Button variant="outline" size="sm" onClick={() => setReload(reload + 1)}>Retry</Button></p>
            : !presets.length ? <p className="muted">Loading configurations…</p> : (
              <div className="preset-grid">
                {presets.map((preset, index) => {
                  const locked = preset.status !== "available";
                  return <button key={preset.id} id={`preset-${preset.id}`} className="preset-card" disabled={locked || busy}
                    onClick={() => configure(preset)} title={locked ? preset.description : undefined}>
                    <div className="preset-visual"><SpecimenArt palette={preset.palette} seed={13 + index * 7} />
                      <span className={`preset-status ${locked ? "locked" : ""}`}>{locked ? <><Lock size={10} /> {preset.status}</> : <><span /> Available</>}</span>
                    </div>
                    <div className="preset-info"><h3>{preset.name}</h3><p>{preset.description}</p></div>
                  </button>;
                })}
              </div>
            )}
        </section>
        <div className="library-tools" aria-label="Research tools">
          <Link href="/lab"><Beaker size={17} /><strong>Training Lab</strong></Link>
          <Link href="/experiments"><FlaskConical size={17} /><strong>Experiments</strong></Link>
          <button type="button" onClick={() => {
            recent.current?.scrollIntoView({ behavior: reduced || systemReduced ? "instant" : "smooth", block: "nearest" });
            document.getElementById("saved-worlds")?.focus({ preventScroll: true });
          }}><ArchiveRestore size={17} /><strong>Resume World</strong></button>
          <Link href="/settings"><Settings2 size={17} /><strong>Settings</strong></Link>
        </div>
        <SavedWorlds section={recent} presets={presets} resume={async (id) => {
          const active = useWorld.getState().frame;
          if (active?.persistence?.dirty && !window.confirm("Leave the active ecosystem with unsaved changes?")) return;
          useWorld.getState().accept(await resumeWorld(id));
          router.push("/world");
        }} />
      </main>
      {settings && <PreferencesDialog onClose={() => setSettings(false)} />}
      {selected && <Dialog title={selected.name} description={selected.description} onClose={() => !busy && setSelected(null)}>
        <form onSubmit={submit}>
          <div className="config-fields">
            <label>World name<input name="name" defaultValue={selected.name} required maxLength={80} /></label>
            <label>Random seed<input type="number" name="seed" min="-2147483648" max="2147483647" defaultValue={42} required /></label>
            <label>Initial population<input type="number" name="population" min="1" max="300" defaultValue={selected.population} required /></label>
            <label>Initial nutrients<input type="number" name="food" min="0" max="450" defaultValue={selected.food} required /></label>
            <label>Nutrients per second<input type="number" name="regeneration" min="0" max="50" defaultValue={selected.regeneration} required /></label>
            <label>Basal demand<input type="number" name="metabolism" min="0.1" max="3" step="0.01" defaultValue={selected.metabolism} required /></label>
            <label>Predator founders (%)<input type="number" name="predators" min="0" max="50" defaultValue={Math.round((selected.predators ?? 0.1) * 100)} required /></label>
            <label>Founder genomes<select name="stock"><option value="random">Random neural genomes</option>{champion && <option value="champion">Saved NEAT champion</option>}</select></label>
            <label>Extinction response<select name="extinction" title="Recovery uses a populated saved checkpoint. Experiment restarts once using the same seed.">
              <option value="natural">Natural · permanent extinction</option><option value="resilience">Resilience · introduce founders</option>
              <option value="recovery">Recovery · restore checkpoint</option><option value="experiment">Experiment · repeat this seed</option>
            </select></label>
          </div>
          {selected.id === "custom" && <details className="research-disclosure"><summary>Environmental physics</summary>
            <div className="config-fields">
              <label>Fluid drag<input name="drag" type="number" min="0.2" max="5" step="0.05" defaultValue="1.25" required /></label>
              <label>Biome layout<select name="biome"><option value="">All five biomes</option><option value="genesis">Genesis Zone</option>
                <option value="frozen">Frozen Abyss</option><option value="toxic">Toxic Wasteland</option>
                <option value="predator">Predator Territory</option><option value="luminous">Luminous Forest</option></select></label>
            </div>
            <label className="toggle-row">Reproduction<input type="checkbox" name="reproduction" defaultChecked /></label>
            <label className="toggle-row">Chemical signaling<input type="checkbox" name="communication" defaultChecked /></label>
          </details>}
          {error && <p className="error-text" role="alert">{error}</p>}
          <Button disabled={busy} className="dialog-submit"><Zap size={16} /> {busy ? "Initializing…" : "Initialize ecosystem"}</Button>
        </form>
      </Dialog>}
    </>
  );
}
