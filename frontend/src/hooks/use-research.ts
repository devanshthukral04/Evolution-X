"use client";
import { useCallback, useEffect, useState } from "react";
import { researchJob, researchJobs, researchSocket } from "@/lib/research";
import type { Job, JobItem, ResearchKind, Status } from "@/types/research";

export const activeStatus = (status?: Status) => status !== undefined && ["starting", "running", "paused", "stopping"].includes(status);

export function useResearch(kind: ResearchKind) {
  const [id, select] = useState("");
  const [state, setState] = useState<Job | null>(null);
  const [archive, setArchive] = useState<JobItem[]>([]);
  const [error, setError] = useState("");
  const [connected, setConnected] = useState(false);
  const refresh = useCallback(() => researchJobs(kind).then(setArchive).catch((failure) => setError(failure.message)), [kind]);
  const accept = useCallback((data: Job) => setState((prior) =>
    prior?.id === data.id && prior.revision > data.revision ? prior : data), []);

  useEffect(() => {
    const controller = new AbortController();
    const requested = new URLSearchParams(window.location.search).get("job");
    void researchJobs(kind, controller.signal).then((list) => {
      setArchive(list);
      select(requested ?? list[0]?.id ?? "");
    }).catch((failure) => { if (!controller.signal.aborted) setError(failure.message); });
    return () => controller.abort();
  }, [kind]);

  useEffect(() => {
    if (!id) return;
    const controller = new AbortController();
    let retry: ReturnType<typeof setTimeout>;
    let socket: WebSocket | undefined;
    const open = () => {
      socket = new WebSocket(researchSocket(kind, id));
      socket.onmessage = (event) => {
        if (controller.signal.aborted) return;
        setConnected(true);
        accept(JSON.parse(event.data));
      };
      socket.onclose = (event) => {
        if (controller.signal.aborted) return;
        setConnected(false);
        if (![1000, 1008].includes(event.code)) retry = setTimeout(open, 1000);
      };
    };
    retry = setTimeout(open, 0);
    void researchJob(kind, id, controller.signal).then(accept).catch((failure) => {
      if (!controller.signal.aborted) setError(failure.message);
    });
    return () => { controller.abort(); clearTimeout(retry); socket?.close(); setConnected(false); };
  }, [kind, id, accept]);

  useEffect(() => { if (state && !activeStatus(state.status)) void refresh(); }, [state?.status, refresh]);
  return { archive, id, select, state: state?.id === id ? state : null, accept, error, setError, refresh, connected };
}
