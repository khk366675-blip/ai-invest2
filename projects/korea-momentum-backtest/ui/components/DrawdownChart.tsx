"use client";

import { Area, AreaChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { formatPercent } from "@/lib/format";

export function DrawdownChart({ data }: { data: { date: string; drawdown: number }[] }) {
  if (!data.length) return <div className="panel-soft p-5 text-sm text-slate-400">Drawdown data is unavailable.</div>;
  return (
    <div className="panel p-4">
      <div className="mb-3 text-sm font-semibold text-white">Drawdown</div>
      <div className="h-72">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={data}>
            <XAxis dataKey="date" tick={{ fill: "#94a3b8", fontSize: 11 }} minTickGap={38} />
            <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} tickFormatter={(v) => formatPercent(v, 0)} />
            <Tooltip formatter={(value) => formatPercent(value)} contentStyle={{ background: "#0b111d", border: "1px solid rgba(148,163,184,.18)" }} />
            <Area type="monotone" dataKey="drawdown" stroke="#fb7185" fill="#fb7185" fillOpacity={0.22} />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
