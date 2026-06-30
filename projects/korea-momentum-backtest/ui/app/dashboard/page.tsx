import { DataTable } from "@/components/DataTable";
import { DrawdownChart } from "@/components/DrawdownChart";
import { EquityCurveChart } from "@/components/EquityCurveChart";
import { ExposureChart } from "@/components/ExposureChart";
import { KpiCard } from "@/components/KpiCard";
import { MonthlyReturnChart } from "@/components/MonthlyReturnChart";
import { StatusBadge } from "@/components/StatusBadge";
import { dataFiles, readCsv, readJson } from "@/lib/data";
import { asNumber, formatPercent } from "@/lib/format";
import { drawdownSeries, latestDate, latestExposure, mergeEquityBenchmark, riskStatus } from "@/lib/metrics";

type Summary = Record<string, number>;

export default function DashboardPage() {
  const summary = readJson<Summary>(dataFiles.summary);
  const equity = readCsv(dataFiles.equityCurve);
  const benchmark = readCsv(dataFiles.benchmarkCurve);
  const monthly = readCsv(dataFiles.monthlyReturns);
  const signal = readCsv(dataFiles.currentSignal);
  const alerts = readCsv(dataFiles.dailyMonitoring);
  const orderPlan = readCsv(dataFiles.orderPlan);
  const exposure = latestExposure(equity, signal);
  const status = riskStatus(alerts);
  const selected = signal.filter((row) => row.selected === true || row.selected === "True");

  return (
    <div className="space-y-6">
      <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-6">
        <KpiCard label="Total Return" value={summary ? formatPercent(summary.strategy_return) : "-"} tone="positive" />
        <KpiCard label="Excess Return" value={summary ? formatPercent(summary.excess_return) : "-"} tone={asNumber(summary?.excess_return) >= 0 ? "positive" : "negative"} />
        <KpiCard label="Max Drawdown" value={summary ? formatPercent(summary.max_drawdown) : "-"} tone="negative" />
        <KpiCard label="Sharpe" value={summary ? asNumber(summary.sharpe).toFixed(2) : "-"} />
        <KpiCard label="Stock Exposure" value={formatPercent(exposure.stock)} caption="Current Variant A target" />
        <KpiCard label="Cash Weight" value={formatPercent(exposure.cash)} />
      </section>

      <section className="grid gap-4 xl:grid-cols-[1fr_320px]">
        <div className="panel p-5">
          <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="text-sm text-slate-400">Strategy</div>
              <div className="mt-1 text-lg font-semibold text-white">Variant A · Monthly</div>
            </div>
            <StatusBadge value={status} />
          </div>
          <div className="grid gap-3 md:grid-cols-4">
            <div className="panel-soft p-3 text-sm"><div className="text-slate-500">Latest Data</div><div className="mt-1 text-white">{latestDate(equity)}</div></div>
            <div className="panel-soft p-3 text-sm"><div className="text-slate-500">Signal Date</div><div className="mt-1 text-white">{latestDate(signal, "signal_date")}</div></div>
            <div className="panel-soft p-3 text-sm"><div className="text-slate-500">Trades</div><div className="mt-1 text-white">{summary?.number_of_trades ?? "-"}</div></div>
            <div className="panel-soft p-3 text-sm"><div className="text-slate-500">Turnover</div><div className="mt-1 text-white">{summary ? asNumber(summary.turnover).toFixed(2) : "-"}</div></div>
          </div>
        </div>
        <ExposureChart stock={exposure.stock} cash={exposure.cash} />
      </section>

      <section className="grid gap-4 xl:grid-cols-2">
        <EquityCurveChart data={mergeEquityBenchmark(equity, benchmark)} />
        <DrawdownChart data={drawdownSeries(equity)} />
      </section>

      <MonthlyReturnChart data={monthly.map((row) => ({ month: String(row.month), monthly_return: asNumber(row.monthly_return) }))} />

      <section className="grid gap-4 xl:grid-cols-3">
        <div className="xl:col-span-2">
          <h2 className="mb-3 text-base font-semibold text-white">Current Signal Summary</h2>
          <DataTable
            rows={selected}
            columns={[
              { key: "momentum_rank", label: "Rank" },
              { key: "tic", label: "Tic" },
              { key: "target_weight", label: "Target", format: "percent" },
              { key: "momentum_return", label: "Momentum", format: "percent" },
              { key: "reason", label: "Reason" },
            ]}
          />
        </div>
        <div className="panel p-5">
          <h2 className="text-base font-semibold text-white">Next Action Summary</h2>
          <div className="mt-4 space-y-3 text-sm text-slate-300">
            <p>Monthly rebalance remains the operating cycle.</p>
            <p>{alerts.length ? "Daily monitoring file is available." : "Daily monitoring file is missing."}</p>
            <p>{orderPlan.length ? "Order plan file is available for manual review." : "Order plan file is missing."}</p>
            <p className="rounded-lg border border-amber-400/25 bg-amber-400/10 p-3 text-amber-100">No order execution is available in this UI.</p>
          </div>
        </div>
      </section>
    </div>
  );
}
