import { API, request } from "@/lib/api";
import type { ChampionItem, Evaluation, ExperimentSettings, Genome, Job, JobItem, LabSettings, ResearchKind, Results } from "@/types/research";
import type { Frame } from "@/types/world";

export const researchJobs = (kind: ResearchKind, signal?: AbortSignal) => request<JobItem[]>(`/api/research/${kind}`, undefined, signal);
export const researchJob = (kind: ResearchKind, id: string, signal?: AbortSignal) => request<Job>(`/api/research/${kind}/${id}`, undefined, signal);
export const researchSocket = (kind: ResearchKind, id: string) => API.replace(/^http/, "ws") + `/ws/research/${kind}/${id}`;
export const startLab = (settings: LabSettings) => request<Job>("/api/lab", settings);
export const startExperiment = (settings: ExperimentSettings) => request<Job>("/api/experiments", settings);
export const operate = (kind: ResearchKind, id: string, operation: string) =>
  request<Job>(`/api/research/${kind}/${id}/${operation}`, {});
export const result = (kind: ResearchKind, id: string, signal?: AbortSignal) =>
  request<Results>(`/api/research/${kind}/${id}/results`, undefined, signal);
export const artifact = (kind: ResearchKind, id: string, suffix: string) =>
  API + `/api/research/${kind}/${id}/${suffix}`;
export const validateConfiguration = <T extends LabSettings | ExperimentSettings>(kind: ResearchKind, data: object) =>
  request<T>(`/api/research/configuration/${kind}`, data);
export const deleteRun = (kind: ResearchKind, id: string) => request(`/api/research/${kind}/${id}`, undefined, undefined, "DELETE");
export const deleteChampion = (id: string) => request(`/api/champions/${id}`, undefined, undefined, "DELETE");
export const champions = () => request<ChampionItem[]>("/api/champions");
export const championGenome = (id: string, signal?: AbortSignal) => request<Genome>(`/api/champions/${id}`, undefined, signal);
export const importChampion = (name: string, genome: unknown) => request<ChampionItem>("/api/champions", { name, genome });
export const championEvaluations = (id: string, signal?: AbortSignal) => request<Evaluation[]>(`/api/champions/${id}/evaluations`, undefined, signal);
export const evaluateChampion = (id: string) => request<Job>(`/api/champions/${id}/evaluate`, {});
export const transferChampion = (id: string) => request<{ id: number; frame: Frame }>(`/api/champions/${id}/transfer`, {});
export const championDownload = (id: string) => API + `/api/champions/${id}?download=true`;
export const saveCreatureGenome = (id: number, epoch: number) =>
  request<ChampionItem>(`/api/world/creatures/${id}/library?epoch=${epoch}`, {});
