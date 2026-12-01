"use client";
import { useEffect, useState } from "react";
import { Dialog } from "@/components/ui/dialog";
import { worldSettings } from "@/lib/api";
import { usePreferences } from "@/store/world";

export function PreferencesFields() {
  const { reduced, sensors, chemical, quality, update } = usePreferences();
  const [autosave, setAutosave] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    void usePreferences.persist.rehydrate();
    const controller = new AbortController();
    void worldSettings(undefined, controller.signal).then((settings) => setAutosave(settings.autosave)).catch((failure) => {
      if (!controller.signal.aborted) setError(failure.message);
    });
    return () => controller.abort();
  }, []);

  async function updateAutosave(seconds: number) {
    setBusy(true);
    setError("");
    try { setAutosave((await worldSettings(seconds)).autosave); }
    catch (failure) { setError(failure instanceof Error ? failure.message : "Could not update autosave."); }
    finally { setBusy(false); }
  }

  return (
      <div className="settings-fields">
        <label>Graphics quality<select value={quality} onChange={(e) => update({ quality: e.target.value as typeof quality })}><option value="high">High</option><option value="economy">Economy</option></select></label>
        <label>Reduced motion<input type="checkbox" checked={reduced} onChange={(e) => update({ reduced: e.target.checked })} /></label>
        <label>Sensor overlay<input type="checkbox" checked={sensors} onChange={(e) => update({ sensors: e.target.checked })} /></label>
        <label>Chemical overlay<input type="checkbox" checked={chemical} onChange={(e) => update({ chemical: e.target.checked })} /></label>
        <label>World autosave<select value={autosave ?? ""} disabled={busy || autosave === null}
          onChange={(event) => void updateAutosave(Number(event.target.value))}>
          {autosave === null && <option value="">Loading…</option>}
          <option value={0}>Off · manual saves only</option>
          {[15, 30, 60, 120, 300].map((value) => <option key={value} value={value}>{value} seconds</option>)}
        </select></label>
        <p className="muted">Autosave uses real time. The launcher recovers the most recent intact snapshot after a restart.</p>
        {error && <p className="error-text" role="alert">{error}</p>}
      </div>
  );
}

export function PreferencesDialog({ onClose }: { onClose: () => void }) {
  return <Dialog title="Settings" description="Display and local world recovery preferences." onClose={onClose}>
    <PreferencesFields />
  </Dialog>;
}
