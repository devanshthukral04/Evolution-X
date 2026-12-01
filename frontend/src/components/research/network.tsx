"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import type { Champion } from "@/types/research";

const inputNames = ["Food forward", "Food left", "Food right", "Food rear", "Energy", "Health", "Hunger",
  "Predator near", "Prey forward", "Predator left", "Predator right", "Temperature", "Chemical", "Chemical left", "Chemical right"];
const outputNames = ["Thrust", "Turn", "Feed", "Reproduce", "Attack", "Emit"];
const pointColor = { input: "#30e5d1", hidden: "#a78bfa", output: "#a3e635" };

function EvaluationFrame({ sample }: { sample: NonNullable<Champion["activations"][number]["arena"]> }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const ctx = ref.current?.getContext("2d");
    if (!ctx) return;
    ctx.clearRect(0, 0, 360, 240);
    const scale = Math.min(360 / sample.width, 240 / sample.height);
    const left = (360 - sample.width * scale) / 2, top = (240 - sample.height * scale) / 2;
    ctx.fillStyle = "#112530";
    ctx.fillRect(left, top, sample.width * scale, sample.height * scale);
    for (const [,x,y] of sample.food) {
      ctx.fillStyle = "#a3e63587";
      ctx.fillRect(left + x * scale, top + y * scale, 2, 2);
    }
    for (const creature of sample.creatures) {
      ctx.beginPath();
      ctx.arc(left + creature.x * scale, top + creature.y * scale, creature.radius * scale, 0, Math.PI * 2);
      ctx.fillStyle = creature.predator ? "#fb7185" : "#30e5d1";
      ctx.fill();
      if (creature.id === 1) {
        ctx.strokeStyle = "#e9f2ef";
        ctx.lineWidth = 2;
        ctx.stroke();
      }
    }
  }, [sample]);
  return <canvas className="evaluation-frame" width={360} height={240} role="img"
    aria-label="Recorded evaluation positions, with the focal organism outlined" ref={ref} />;
}

export function Network({ title, record }: { title: string; record: Champion }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [sample, setSample] = useState(0);
  const [node, setNode] = useState<number | null>(null);
  const [connection, setConnection] = useState<number | null>(null);
  const [disabled, setDisabled] = useState(true);
  const outputCount = record.genome.version === 2 ? 6 : 4;
  const inCount = record.genome.version === 2 ? 15 : 7;
  const activation = record.activations[Math.min(sample, record.activations.length - 1)];
  const map = useMemo(() => {
    const inputs = Array.from({length: inCount}, (_, index) => -index - 1);
    const outputs = Array.from({length: outputCount}, (_, index) => index);
    const hidden = record.genome.nodes.filter((node) => node.key >= outputCount).map((node) => node.key);
    const groups = [inputs, ...Array.from({length: Math.max(1, Math.ceil(hidden.length / 13))},
      (_, index) => hidden.slice(index * 13, (index + 1) * 13)), outputs];
    const coordinates = new Map<number, { x: number; y: number; kind: keyof typeof pointColor }>();
    groups.forEach((keys, column) => {
      keys.forEach((key, index) => coordinates.set(key, {
        x: 25 + (column / (groups.length - 1)) * 470,
        y: (index + 1) * 244 / (keys.length + 1),
        kind: column === 0 ? "input" : column === groups.length - 1 ? "output" : "hidden",
      }));
    });
    return coordinates;
  }, [record.genome, inCount, outputCount]);
  const name = (key: number) => key < 0 ? inputNames[-key - 1] : key < outputCount ? outputNames[key] : `Hidden ${key}`;
  const edges = record.genome.connections.filter((edge) => disabled || edge.enabled);
  const selectedEdge = edges.find((edge) => edge.innovation === connection);
  useEffect(() => {
    const ctx = canvas.current?.getContext("2d");
    if (!ctx) return;
    ctx.clearRect(0, 0, 520, 244);
    for (const edge of edges) {
      const from = map.get(edge.source), to = map.get(edge.target);
      if (!from || !to) continue;
      const selected = connection === edge.innovation || node === edge.source || node === edge.target;
      const strength = Math.abs(edge.weight);
      ctx.strokeStyle = edge.enabled ? edge.weight >= 0 ? "#30e5d1" : "#a78bfa" : "#698093";
      ctx.globalAlpha = selected ? 0.98 : edge.enabled ? 0.16 + Math.min(strength * 0.12, 0.38) : 0.23;
      ctx.lineWidth = selected ? 2 : 0.6 + Math.min(strength * 0.45, 2.5);
      ctx.setLineDash(edge.enabled ? [] : [4, 4]);
      ctx.beginPath();
      ctx.moveTo(from.x, from.y);
      ctx.bezierCurveTo(from.x + (to.x - from.x) * 0.42, from.y, to.x - (to.x - from.x) * 0.35, to.y, to.x, to.y);
      ctx.stroke();
    }
    ctx.setLineDash([]);
    ctx.globalAlpha = 1;
    for (const [id, point] of map) {
      const value = Math.abs(activation?.values[id] ?? 0);
      ctx.beginPath();
      ctx.arc(point.x, point.y, node === id ? 6.5 : 4.7, 0, Math.PI * 2);
      ctx.fillStyle = "#0b1521";
      ctx.fill();
      ctx.strokeStyle = pointColor[point.kind];
      ctx.lineWidth = 1.3 + value * 1.4;
      ctx.shadowBlur = value * 13;
      ctx.shadowColor = pointColor[point.kind];
      ctx.stroke();
      ctx.shadowBlur = 0;
    }
  }, [activation, connection, edges, map, node]);
  const nodeGene = record.genome.nodes.find((item) => item.key === node);
  const selectedValue = node === null ? undefined : activation?.values[node];
  return <section className="network-card">
    <div className="panel-heading"><h3>{title}</h3><span>Genome {record.id}</span></div>
    <p className="network-meta">Schema v{record.genome.version} · {inCount} inputs · {record.genome.nodes.length - outputCount} hidden · {outputCount} outputs
      {record.fitness !== null && <> · Fitness {record.fitness.toFixed(3)}</>}</p>
    <canvas ref={canvas} width={520} height={244} aria-label={title + " neural topology"} role="img"
      onClick={(event) => {
        const box = event.currentTarget.getBoundingClientRect();
        const x = (event.clientX - box.left) / box.width * 520;
        const y = (event.clientY - box.top) / box.height * 244;
        let best: number | null = null, distance = 15;
        for (const [key, point] of map) {
          const candidate = Math.hypot(point.x - x, point.y - y);
          if (candidate < distance) { best = key; distance = candidate; }
        }
        setNode(best); setConnection(null);
      }} />
    <div className="network-key"><span>Inputs</span><span>Hidden / negative</span><span>Outputs</span><span>Dashed disabled</span></div>
    {record.activations.length > 0 && <label className="research-range">
      <span>Evaluation activation · tick {activation?.tick ?? "—"}</span>
      <input type="range" aria-label={title + " activation sample"} min="0" max={record.activations.length - 1}
        value={Math.min(sample, record.activations.length - 1)} onChange={(event) => setSample(Number(event.target.value))} />
    </label>}
    {activation?.arena && <details className="nested-detail"><summary>Recorded evaluation frame</summary>
      <EvaluationFrame sample={activation.arena} /></details>}
    <div className="research-fields">
      <label className="research-field"><span>Inspect neuron</span><select aria-label={title + " neuron"} value={node ?? ""}
        onChange={(event) => { setConnection(null); setNode(event.target.value ? Number(event.target.value) : null); }}>
        <option value="">Choose a neuron</option>{[...map.keys()].map((key) => <option key={key} value={key}>{name(key)}</option>)}
      </select></label>
      <label className="research-field"><span>Inspect connection</span><select aria-label={title + " connection"} value={connection ?? ""}
        onChange={(event) => { setNode(null); setConnection(event.target.value ? Number(event.target.value) : null); }}>
        <option value="">Choose a connection</option>
        {edges.map((edge) => <option key={edge.innovation} value={edge.innovation}>
          {name(edge.source)} → {name(edge.target)}{edge.enabled ? "" : " · disabled"}
        </option>)}
      </select></label>
    </div>
    <label className="research-check"><input type="checkbox" checked={disabled} onChange={(event) => setDisabled(event.target.checked)} />Show disabled connections</label>
    {node !== null && <p className="network-readout">
      {name(node)} · Activation {selectedValue === undefined ? "unrecorded" : selectedValue.toFixed(4)}
      {nodeGene && <> · Bias {nodeGene.bias.toFixed(3)} · Response {nodeGene.response.toFixed(3)}</>}
    </p>}
    {selectedEdge && <p className="network-readout">Innovation {selectedEdge.innovation} · Weight {selectedEdge.weight.toFixed(4)} · {selectedEdge.enabled ? "Enabled" : "Disabled"}</p>}
    {record.components && <details className="nested-detail"><summary>Weighted fitness inputs</summary>
      <dl className="readouts">{Object.entries(record.components).map(([key, value]) =>
        <div key={key}><dt>{key}</dt><dd>{value.toFixed(3)}</dd></div>)}</dl></details>}
  </section>;
}
