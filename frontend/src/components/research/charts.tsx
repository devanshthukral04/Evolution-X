"use client";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { ReactNode } from "react";

export const colors = ["#30e5d1", "#a78bfa", "#a3e635", "#fb7185", "#79aafa", "#f3b871", "#66c5ab", "#cfb7d9"];
const tooltip = { background: "#101923", border: "1px solid #263e4e", borderRadius: 7, color: "#e3f2f1", fontSize: 12 };
const axes = { fill: "#9bb1be", fontSize: 11 };

export function Plot({ title, children }: { title: string; children: ReactNode }) {
  return <section className="research-plot"><h3>{title}</h3>{children}</section>;
}

export function Trend({ data, series, x = "generation" }: {
  data: object[]; series: { key: string; label: string }[]; x?: string;
}) {
  return <ResponsiveContainer height={190} width="100%" minWidth={1}>
    <LineChart data={data} margin={{ left: -13, right: 14, top: 8, bottom: 0 }}>
      <CartesianGrid stroke="#203342" vertical={false} />
      <XAxis dataKey={x} tick={axes} minTickGap={16} />
      <YAxis tick={axes} />
      <Tooltip contentStyle={tooltip} labelStyle={{ color: "#b1c9d4" }} labelFormatter={(value) => `${x === "generation" ? "Generation" : "Tick"} ${value}`} />
      {series.length > 1 && <Legend wrapperStyle={{fontSize: "0.75rem"}} />}
      {series.map(({key, label}, index) => <Line key={key} dataKey={key} name={label} type="linear" stroke={colors[index % colors.length]}
        dot={data.length < 20 ? { r: 2.2 } : false} strokeWidth={1.8} isAnimationActive={false} />)}
    </LineChart>
  </ResponsiveContainer>;
}

export function Bars({ data, x, keys }: { data: object[]; x: string; keys: { key: string; label: string }[] }) {
  return <ResponsiveContainer height={190} width="100%" minWidth={1}>
    <BarChart data={data} margin={{ left: -14, right: 12, top: 8, bottom: 0 }}>
      <CartesianGrid stroke="#203342" vertical={false} />
      <XAxis dataKey={x} tick={axes} minTickGap={14} />
      <YAxis tick={axes} allowDecimals />
      <Tooltip contentStyle={tooltip} labelStyle={{ color: "#b1c9d4" }} cursor={{ fill: "#24394650" }} />
      {keys.length > 1 && <Legend wrapperStyle={{fontSize: "0.75rem"}} />}
      {keys.map(({key, label}, index) => <Bar key={key} dataKey={key} name={label} fill={colors[index % colors.length]}
        radius={[3, 3, 0, 0]} isAnimationActive={false} />)}
    </BarChart>
  </ResponsiveContainer>;
}
