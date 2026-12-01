"use client";
import { useEffect } from "react";
import { STREAM, world } from "@/lib/api";
import { useWorld } from "@/store/world";

export function useWorldStream() {
  useEffect(() => {
    const controller = new AbortController();
    let socket: WebSocket | undefined;
    let retry: ReturnType<typeof setTimeout>;
    let attempts = 0;
    let stopped = false;
    const connect = () => {
      useWorld.getState().connect("connecting");
      socket = new WebSocket(STREAM);
      socket.onmessage = (event) => {
        attempts = 0;
        useWorld.getState().accept(JSON.parse(event.data));
        useWorld.getState().connect("live");
      };
      socket.onclose = () => {
        if (stopped) return;
        useWorld.getState().connect("offline");
        retry = setTimeout(connect, Math.min(8000, 500 * 2 ** attempts++));
      };
    };
    void world(controller.signal).then(useWorld.getState().accept).catch(() => {});
    // React development mode immediately cleans up and replays the effects.
    // Defer opening the socket so the first pass never starts a handshake.
    retry = setTimeout(connect, 0);
    return () => {
      stopped = true;
      controller.abort();
      clearTimeout(retry);
      socket?.close();
    };
  }, []);
}
