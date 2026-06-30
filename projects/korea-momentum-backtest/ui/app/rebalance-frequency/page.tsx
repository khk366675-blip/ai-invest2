import { BarChart3 } from "lucide-react";
import { DataTable } from "@/components/DataTable";
import { KpiCard } from "@/components/KpiCard";
import { dataFiles, readCsv } from "@/lib/data";
import { formatMoney, formatPercent } from "@/lib/format";
import { RebalanceBarChart } from "./rebalance-chart";

export default function RebalanceFrequencyPage() {
  const comparison = readCsv(dataFiles.rebalanceFrequency);
  const monthly = readCsv(dataFiles.rebalanceMonthly);
  const monthlyRow = comparison.find((row) => row.rebalance_frequency === "monthly");

  return (
    <div className="space-y-6">
      <section className="grid gap-4 md:grid-cols-3">
        <KpiCard label="Recommended" value="Monthly" tone="positive" caption="Base operating frequency" />
        <KpiCard label="Monthly Return" value={monthlyRow ? formatPercent(monthlyRow.strategy_return) : "-"} />
        <KpiCard label="Monthly Cost" value={monthlyRow ? formatMoney(monthlyRow.total_trade_cost) : "-"} />
      </section>

      <div className="panel p-5">
        <div className="flex items-center gap-3">
          <BarChart3 className="text-teal-300" size={20} />
          <h2 className="text-base font-semibold text-white">Conclusion</h2>
        </div>
        <div className="mt-3 grid gap-3 text-sm text-slate-300 md:grid-cols-3">
          <p className="panel-soft p-3">Monthly is recommended for the practical operating strategy.</p>
          <p className="panel-soft p-3">Daily and weekly rebalancing are excluded due to higher turnover and cost.</p>
          <p className="panel-soft p-3">Daily monitoring remains alert-only and does not generate orders.</p>
        </div>
      </div>

      <RebalanceBarChart data={comparison} />

      <section>
        <h2 className="mb-3 text-base font-semibold text-white">Frequency Comparison</h2>
        <DataTable
          rows={comparison}
          columns={[
            { key: "rebalance_frequency", label: "Frequency" },
            { key: "strategy_return", label: "Return", format: "percent" },
            { key: "kospi_return", label: "KOSPI", format: "percent" },
            { key: "excess_return", label: "Excess", format: "percent" },
            { key: "max_drawdown", label: "MDD", format: "percent" },
            { key: "sharpe", label: "Sharpe" },
            { key: "number_of_trades", label: "Trades" },
            { key: "turnover", label: "Turnover" },
            { key: "total_trade_cost", label: "Cost", format: "money" },
          ]}
        />
      </section>

      <section>
        <h2 className="mb-3 text-base font-semibold text-white">Monthly Loss Detail</h2>
        <DataTable
          rows={monthly}
          columns={[
            { key: "rebalance_frequency", label: "Frequency" },
            { key: "month", label: "Month" },
            { key: "monthly_return", label: "Return", format: "percent" },
            { key: "kospi_return", label: "KOSPI", format: "percent" },
            { key: "monthly_turnover", label: "Turnover" },
            { key: "trade_cost", label: "Cost", format: "money" },
          ]}
        />
      </section>
    </div>
  );
}
