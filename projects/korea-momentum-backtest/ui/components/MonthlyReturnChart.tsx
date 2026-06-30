"use client";

import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { formatPercent } from "@/lib/format";

export function MonthlyReturnChart({ data }: { data: { month: string; monthly_return: number }[] }) {
  if (!data.length) return <div className="panel-soft p-5 text-sm text-slate-400">Monthly returns file is missing.</div>;
  return (
    <div className="panel p-4">
      <div className="mb-3 text-sm font-semibold text-white">Monthly Returns</div>
      <div className="h-72">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data}>
            <XAxis dataKey="month" tick={{ fill: "#94a3b8", fontSize: 11 }} minTickGap={18} />
            <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} tickFormatter={(v) => formatPercent(v, 0)} />
            <Tooltip formatter={(value) => formatPercent(value)} contentStyle={{ background: "#0b111d", border: "1px solid rgba(148,163,184,.18)" }} />
            <Bar dataKey="monthly_return">
              {data.map((row) => (
                <Cell key={row.month} fill={row.monthly_return >= 0 ? "#34d399" : "#fb7185"} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
