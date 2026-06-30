import { AlertTriangle } from "lucide-react";
import { DataTable } from "@/components/DataTable";
import { KpiCard } from "@/components/KpiCard";
import { StatusBadge } from "@/components/StatusBadge";
import { dataFiles, readCsv } from "@/lib/data";
import { asNumber, formatNumber, formatPercent } from "@/lib/format";
import { latestDate, riskStatus } from "@/lib/metrics";

export default function DailyMonitoringPage() {
  const rows = readCsv(dataFiles.dailyMonitoring);
  const status = riskStatus(rows);
  const kospi = rows.find((row) => row.check === "kospi_month_high_drawdown");
  const candidateCount = rows.find((row) => row.check === "selected_candidate_count");
  const below60 = rows.filter((row) => row.check === "selected_below_60ma" && row.status !== "ok").length;
  const negativeMomentum = rows.filter((row) => row.check === "selected_120d_momentum_negative" && row.status !== "ok").length;

  return (
    <div className="space-y-6">
      <div className="rounded-lg border border-amber-400/25 bg-amber-400/10 p-4 text-sm text-amber-100">
        <div className="flex items-center gap-2 font-medium"><AlertTriangle size={16} /> Daily monitoring is alert-only.</div>
        <p className="mt-2">It does not generate buy/sell orders. Next action is to wait until the next monthly rebalance unless manually reviewed.</p>
      </div>

      <section className="grid gap-4 md:grid-cols-5">
        <KpiCard label="Risk Status" value={status} />
        <KpiCard label="KOSPI MTD DD" value={kospi ? formatPercent(kospi.value) : "-"} />
        <KpiCard label="Candidate Count" value={candidateCount ? formatNumber(candidateCount.value, 0) : "-"} />
        <KpiCard label="Below 60MA" value={String(below60)} tone={below60 ? "negative" : "positive"} />
        <KpiCard label="Negative 120D" value={String(negativeMomentum)} tone={negativeMomentum ? "negative" : "positive"} />
      </section>

      <div className="panel p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="text-sm text-slate-400">Latest monitoring date</div>
            <div className="mt-1 text-lg font-semibold text-white">{latestDate(rows)}</div>
          </div>
          <StatusBadge value={status} />
        </div>
      </div>

      <DataTable
        rows={rows}
        columns={[
          { key: "date", label: "Date" },
          { key: "check", label: "Type" },
          { key: "ticker", label: "Ticker" },
          { key: "status", label: "Status", format: "badge" },
          { key: "value", label: "Value" },
          { key: "message", label: "Message" },
        ]}
      />
    </div>
  );
}
