import type { Frame, Inspection, Preset, SavedWorld, WorldRequest } from "@/types/world";

export const API = process.env.NEXT_PUBLIC_EVOLUTIONX_API ?? "http://127.0.0.1:8000";
export const STREAM = API.replace(/^http/, "ws") + "/ws/world";

export async function request<T>(path: string, data?: object, signal?: AbortSignal, method?: "DELETE"): Promise<T> {
  const response = await fetch(API + path, {
    signal, cache: "no-store", method,
    ...(data && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) }),
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const detail = Array.isArray(body.detail) ? body.detail.slice(0, 3).map(
      (item: {loc?: string[]; msg: string}) => `${item.loc?.slice(1).join(" · ") || "Settings"}: ${item.msg}`,
    ).join(" ") : body.detail;
    throw new Error(typeof detail === "string" ? detail : `Request failed (${response.status})`);
  }
  return response.json();
}

export const catalog = (signal?: AbortSignal) =>
  request<{ presets: Preset[]; champion_available: boolean }>("/api/presets", undefined, signal);
export const world = (signal?: AbortSignal) => request<Frame>("/api/world", undefined, signal);
export const createWorld = (data: WorldRequest) => request<Frame>("/api/world", data);
export const command = (epoch: number, type: string, data?: number | object) =>
  request<Frame>("/api/world/command", { epoch, type, ...(typeof data === "number" ? { value: data } : data) });
export const inspect = (epoch: number, id: number, signal?: AbortSignal) =>
  request<Inspection>(`/api/world/creatures/${id}?epoch=${epoch}`, undefined, signal);
export const savedWorlds = (signal?: AbortSignal) => request<SavedWorld[]>("/api/worlds", undefined, signal);
export const saveWorld = (epoch: number, name?: string) => request<Frame>("/api/worlds/save", { epoch, name });
export const resumeWorld = (id: string) => request<Frame>(`/api/worlds/${id}/resume`, {});
export const duplicateWorld = (id: string) => request<SavedWorld>(`/api/worlds/${id}/duplicate`, {});
export const renameWorld = (id: string, name: string) => request<SavedWorld>(`/api/worlds/${id}/rename`, { name });
export const deleteWorld = (id: string) => request(`/api/worlds/${id}`, undefined, undefined, "DELETE");
export async function importWorld(file: File) {
  const response = await fetch(API + "/api/worlds/import", { method: "POST", body: file });
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail ?? "Could not import the ecosystem.");
  return data as SavedWorld;
}
export const worldSettings = (autosave?: number, signal?: AbortSignal) =>
  request<{ autosave: number; active_id: string | null }>("/api/world-settings", autosave === undefined ? undefined : { autosave }, signal);
