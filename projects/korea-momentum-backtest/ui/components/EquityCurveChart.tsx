"use client";

import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { formatMoney } from "@/lib/format";

export function EquityCurveChart({ data }: { data: { date: string; strategy: number; kospi: number | null }[] }) {
  if (!data.length) return <div className="panel-soft p-5 text-sm text-slate-400">Equity curve file is missing.</div>;
  return (
    <div className="panel p-4">
      <div className="mb-3 text-sm font-semibold text-white">Equity Curve</div>
      <div className="h-80">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data}>
            <XAxis dataKey="date" tick={{ fill: "#94a3b8", fontSize: 11 }} minTickGap={38} />
            <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} tickFormatter={(v) => `${Math.round(Number(v) / 1_000_000)}M`} />
            <Tooltip formatter={(value) => formatMoney(value)} contentStyle={{ background: "#0b111d", border: "1px solid rgba(148,163,184,.18)" }} />
            <Line type="monotone" dataKey="strategy" stroke="#2dd4bf" strokeWidth={2} dot={false} />
            <Line type="monotone" dataKey="kospi" stroke="#94a3b8" strokeWidth={2} dot={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
