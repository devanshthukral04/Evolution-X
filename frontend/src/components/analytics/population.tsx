"use client";
import { Activity } from "lucide-react";
import { Area, AreaChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useWorld } from "@/store/world";

export function PopulationChart() {
  const history = useWorld((state) => state.history);
  const tickHz = useWorld((state) => state.frame?.tick_hz ?? 30);
  const latest = history.at(-1), earlier = history.at(0);
  const seconds = latest && earlier && (latest.tick - earlier.tick) / tickHz;
  return <details className="instrument" open><summary><Activity size={16} /><span>Population history</span></summary>
    <div className="instrument-body chart">
      {history.length < 2 ? <p className="muted">Waiting for population samples.</p> :
        <ResponsiveContainer width="100%" height={90} minWidth={1}>
          <AreaChart data={history} margin={{ top: 6, bottom: 0, left: 0, right: 4 }}>
            <XAxis dataKey="tick" hide /><YAxis hide domain={[0, "dataMax + 5"]} />
            <Tooltip labelFormatter={(tick) => `Tick ${tick}`} contentStyle={{ background: "#101923", border: "1px solid #285158", fontSize: 13 }} />
            <Area dataKey="population" name="Population" type="linear" stroke="#30e5d1" strokeWidth={1.4} fill="#30e5d1" fillOpacity={0.1} isAnimationActive={false} />
          </AreaChart>
        </ResponsiveContainer>}
      {!!seconds && latest?.births !== undefined && earlier?.births !== undefined &&
        latest.deaths !== undefined && earlier.deaths !== undefined && <dl className="readouts">
          <div><dt>Births per simulated second</dt><dd>{((latest.births - earlier.births) / seconds).toFixed(2)}</dd></div>
          <div><dt>Deaths per simulated second</dt><dd>{((latest.deaths - earlier.deaths) / seconds).toFixed(2)}</dd></div>
        </dl>}
    </div>
  </details>;
}
