"use client";

import { Pie, PieChart, ResponsiveContainer, Tooltip, Cell } from "recharts";
import { formatPercent } from "@/lib/format";

export function ExposureChart({ stock, cash }: { stock: number; cash: number }) {
  const data = [
    { name: "Stock", value: stock },
    { name: "Cash", value: cash },
  ];
  return (
    <div className="panel p-4">
      <div className="mb-3 text-sm font-semibold text-white">Current Exposure</div>
      <div className="h-56">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie data={data} innerRadius={54} outerRadius={82} paddingAngle={4} dataKey="value">
              <Cell fill="#2dd4bf" />
              <Cell fill="#64748b" />
            </Pie>
            <Tooltip formatter={(value) => formatPercent(value)} contentStyle={{ background: "#0b111d", border: "1px solid rgba(148,163,184,.18)" }} />
          </PieChart>
        </ResponsiveContainer>
      </div>
      <div className="grid grid-cols-2 gap-2 text-sm">
        <div className="rounded-lg bg-teal-400/10 p-2 text-teal-200">Stock {formatPercent(stock)}</div>
        <div className="rounded-lg bg-slate-400/10 p-2 text-slate-200">Cash {formatPercent(cash)}</div>
      </div>
    </div>
  );
}
