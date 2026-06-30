import { CheckCircle2, XCircle } from "lucide-react";
import { DataTable } from "@/components/DataTable";
import { KpiCard } from "@/components/KpiCard";
import { fileStatus, projectRoot } from "@/lib/data";

export default function SettingsPage() {
  const files = fileStatus();
  const existing = files.filter((file) => file.exists).length;

  return (
    <div className="space-y-6">
      <section className="grid gap-4 md:grid-cols-4">
        <KpiCard label="Project Root" value="korea-momentum-backtest" caption={projectRoot} />
        <KpiCard label="Files Found" value={`${existing}/${files.length}`} />
        <KpiCard label="Base Strategy" value="Variant A" />
        <KpiCard label="Automation" value="Not connected" tone="neutral" />
      </section>

      <section className="grid gap-4 xl:grid-cols-2">
        <div className="panel p-5">
          <h2 className="text-base font-semibold text-white">Strategy Parameters</h2>
          <dl className="mt-4 grid grid-cols-2 gap-3 text-sm">
            <dt className="text-slate-500">top_n</dt><dd className="text-white">5</dd>
            <dt className="text-slate-500">momentum_window</dt><dd className="text-white">120</dd>
            <dt className="text-slate-500">trend_window</dt><dd className="text-white">60</dd>
            <dt className="text-slate-500">max_position</dt><dd className="text-white">25%</dd>
            <dt className="text-slate-500">rebalance_frequency</dt><dd className="text-white">monthly</dd>
            <dt className="text-slate-500">data sources</dt><dd className="text-white">pykrx / FinanceDataReader fallback</dd>
          </dl>
        </div>
        <div className="panel p-5">
          <h2 className="text-base font-semibold text-white">Safety</h2>
          <div className="mt-4 space-y-3 text-sm text-slate-300">
            <p className="flex items-center gap-2"><CheckCircle2 size={16} className="text-emerald-300" /> Read-only dashboard</p>
            <p className="flex items-center gap-2"><XCircle size={16} className="text-rose-300" /> No broker API</p>
            <p className="flex items-center gap-2"><XCircle size={16} className="text-rose-300" /> No order execution</p>
            <p className="flex items-center gap-2"><XCircle size={16} className="text-rose-300" /> No automatic trading</p>
          </div>
        </div>
      </section>

      <section>
        <h2 className="mb-3 text-base font-semibold text-white">File Status</h2>
        <DataTable
          rows={files}
          columns={[
            { key: "key", label: "Key" },
            { key: "path", label: "Path" },
            { key: "exists", label: "Exists" },
          ]}
        />
      </section>
    </div>
  );
}
