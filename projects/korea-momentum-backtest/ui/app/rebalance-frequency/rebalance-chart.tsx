"use client";

import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { CsvRow } from "@/lib/csv";
import { asNumber, formatMoney, formatPercent } from "@/lib/format";

export function RebalanceBarChart({ data }: { data: CsvRow[] }) {
  const rows = data.map((row) => ({
    frequency: String(row.rebalance_frequency),
    return: asNumber(row.strategy_return),
    mdd: Math.abs(asNumber(row.max_drawdown)),
    trades: asNumber(row.number_of_trades),
    cost: asNumber(row.total_trade_cost),
  }));
  if (!rows.length) return <div className="panel-soft p-5 text-sm text-slate-400">Rebalance frequency results are missing.</div>;
  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <Chart title="Strategy Return" data={rows} keyName="return" formatter={formatPercent} color="#34d399" />
      <Chart title="Max Drawdown Magnitude" data={rows} keyName="mdd" formatter={formatPercent} color="#fb7185" />
      <Chart title="Number of Trades" data={rows} keyName="trades" formatter={(v) => String(Math.round(asNumber(v)))} color="#60a5fa" />
      <Chart title="Total Cost" data={rows} keyName="cost" formatter={formatMoney} color="#f59e0b" />
    </div>
  );
}

function Chart({ title, data, keyName, formatter, color }: { title: string; data: Record<string, number | string>[]; keyName: string; formatter: (value: unknown) => string; color: string }) {
  return (
    <div className="panel p-4">
      <div className="mb-3 text-sm font-semibold text-white">{title}</div>
      <div className="h-64">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data}>
            <XAxis dataKey="frequency" tick={{ fill: "#94a3b8", fontSize: 11 }} />
            <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} />
            <Tooltip formatter={formatter} contentStyle={{ background: "#0b111d", border: "1px solid rgba(148,163,184,.18)" }} />
            <Bar dataKey={keyName} fill={color} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
