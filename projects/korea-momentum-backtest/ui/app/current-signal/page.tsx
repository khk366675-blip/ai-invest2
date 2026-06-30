import { DataTable } from "@/components/DataTable";
import { KpiCard } from "@/components/KpiCard";
import { dataFiles, readCsv } from "@/lib/data";
import { asNumber, formatPercent } from "@/lib/format";
import { latestDate } from "@/lib/metrics";

export default function CurrentSignalPage() {
  const signal = readCsv(dataFiles.currentSignal).length ? readCsv(dataFiles.currentSignal) : readCsv(dataFiles.variantSignalA);
  const b33 = readCsv(dataFiles.signalB33);
  const selected = signal.filter((row) => row.selected === true || row.selected === "True");
  const stockWeight = selected.reduce((sum, row) => sum + asNumber(row.target_weight), 0);

  return (
    <div className="space-y-6">
      <section className="grid gap-4 md:grid-cols-4">
        <KpiCard label="Signal Date" value={latestDate(signal, "signal_date")} />
        <KpiCard label="Selected Names" value={String(selected.length)} />
        <KpiCard label="Target Stock" value={formatPercent(stockWeight)} />
        <KpiCard label="Target Cash" value={formatPercent(Math.max(0, 1 - stockWeight))} />
      </section>

      <section>
        <h2 className="mb-3 text-base font-semibold text-white">Variant A Selection</h2>
        <DataTable
          rows={signal}
          columns={[
            { key: "momentum_rank", label: "Rank" },
            { key: "tic", label: "Tic" },
            { key: "momentum_return", label: "Momentum", format: "percent" },
            { key: "close_signal", label: "Close", format: "integer" },
            { key: "trend_ma_signal", label: "Trend MA", format: "integer" },
            { key: "target_weight", label: "Target Weight", format: "percent" },
            { key: "selected", label: "Selected" },
            { key: "reason", label: "Reason" },
          ]}
        />
      </section>

      <section>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-base font-semibold text-white">B_33 Aggressive Reference</h2>
          <span className="text-xs text-slate-400">Reference only. Variant A remains the base strategy.</span>
        </div>
        <DataTable
          rows={b33}
          columns={[
            { key: "tic", label: "Tic" },
            { key: "target_weight", label: "Target Weight", format: "percent" },
            { key: "momentum_return", label: "Momentum", format: "percent" },
            { key: "selected", label: "Selected" },
            { key: "reason", label: "Reason" },
          ]}
        />
      </section>
    </div>
  );
}
