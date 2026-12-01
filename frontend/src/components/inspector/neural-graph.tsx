"use client";
import { useEffect, useRef } from "react";
import type { Inspection } from "@/types/world";

export function NeuralGraph({ genome, activations }: {
  genome: NonNullable<Inspection["genome"]>; activations: Inspection["activations"];
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const surface = canvas.current!;
    const ctx = surface.getContext("2d")!;
    const { width, height } = surface;
    const inputs = Array.from({ length: genome.version === 2 ? 15 : 7 }, (_, index) => -1 - index);
    const outputCount = genome.version === 2 ? 6 : 4;
    const outputs = Array.from({ length: outputCount }, (_, index) => index);
    const hidden = genome.nodes.map((node) => node.key).filter((key) => key >= outputCount);
    const positions = new Map<number, { x: number; y: number; color: string }>();
    for (const [keys, x, color] of [
      [inputs, 32, "#30e5d1"], [hidden, width / 2, "#a78bfa"], [outputs, width - 32, "#a3e635"],
    ] as const) {
      keys.forEach((key, index) => {
        positions.set(key, { x, y: (index + 1) * height / (keys.length + 1), color });
      });
    }
    ctx.clearRect(0, 0, width, height);
    for (const edge of genome.connections) {
      if (!edge.enabled) continue;
      const from = positions.get(edge.source), to = positions.get(edge.target);
      if (!from || !to) continue;
      const signal = Math.abs(activations?.[edge.source] ?? 0);
      const reach = Math.max(22, Math.abs(to.x - from.x) * 0.32);
      ctx.beginPath();
      ctx.moveTo(from.x, from.y);
      ctx.bezierCurveTo(from.x + reach, from.y, to.x - reach, to.y, to.x, to.y);
      ctx.globalAlpha = 0.17 + Math.min(signal, 1) * 0.44;
      ctx.lineWidth = 1 + Math.min(2, Math.abs(edge.weight) * 0.32);
      ctx.strokeStyle = edge.weight >= 0 ? "#6fe3ca" : "#b28bfa";
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
    for (const [id, point] of positions) {
      const signal = Math.abs(activations?.[id] ?? 0);
      ctx.beginPath();
      ctx.arc(point.x, point.y, 5, 0, Math.PI * 2);
      ctx.fillStyle = "#0a1725";
      ctx.fill();
      ctx.shadowColor = point.color;
      ctx.shadowBlur = signal * 14;
      ctx.strokeStyle = point.color;
      ctx.lineWidth = 1.4 + signal;
      ctx.stroke();
      ctx.shadowBlur = 0;
    }
  }, [genome, activations]);

  return <canvas className="neural-graph" ref={canvas} width={420} height={204}
    role="img" aria-label="Neural topology with live activations" />;
}
