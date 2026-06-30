import { OrderPlanTable } from "@/components/OrderPlanTable";
import { KpiCard } from "@/components/KpiCard";
import { dataFiles, readCsv } from "@/lib/data";
import { asNumber, formatMoney, formatPercent } from "@/lib/format";

const command = "python scripts/generate_monthly_order_plan.py --holdings live/current_holdings_template.csv --cash 10000000 --config configs/korea_rally_2020_2021.yaml --asof latest --outdir live";

export default function OrderPlanPage() {
  const rows = readCsv(dataFiles.orderPlan);
  const totalAssets = rows.reduce((max, row) => Math.max(max, asNumber(row.current_value) + asNumber(row.diff_value)), 0);
  const buyValue = rows.filter((row) => row.action === "BUY").reduce((sum, row) => sum + asNumber(row.estimated_trade_value), 0);
  const sellValue = rows.filter((row) => row.action === "SELL").reduce((sum, row) => sum + asNumber(row.estimated_trade_value), 0);
  const fee = rows.reduce((sum, row) => sum + asNumber(row.estimated_fee), 0);
  const tax = rows.reduce((sum, row) => sum + asNumber(row.estimated_tax), 0);
  const slippage = rows.reduce((sum, row) => sum + asNumber(row.estimated_slippage), 0);
  const targetStock = rows.reduce((sum, row) => sum + asNumber(row.target_weight), 0);

  return (
    <div className="space-y-6">
      <div className="rounded-lg border border-amber-400/25 bg-amber-400/10 p-4 text-sm text-amber-100">
        This screen is for manual order-plan review only. It does not execute orders and has no broker API connection.
      </div>

      {!rows.length ? (
        <div className="panel p-5">
          <h2 className="text-base font-semibold text-white">아직 order_plan.csv가 없습니다.</h2>
          <p className="mt-2 text-sm text-slate-400">먼저 아래 명령어를 프로젝트 루트에서 실행하세요.</p>
          <pre className="mt-4 overflow-auto rounded-lg bg-black/30 p-3 text-xs text-slate-200">{command}</pre>
        </div>
      ) : (
        <>
          <section className="grid gap-4 md:grid-cols-4 xl:grid-cols-7">
            <KpiCard label="Total Assets" value={formatMoney(totalAssets)} />
            <KpiCard label="Target Stock" value={formatPercent(targetStock)} />
            <KpiCard label="Target Cash" value={formatPercent(Math.max(0, 1 - targetStock))} />
            <KpiCard label="Buy Value" value={formatMoney(buyValue)} tone="positive" />
            <KpiCard label="Sell Value" value={formatMoney(sellValue)} tone="negative" />
            <KpiCard label="Fee + Tax" value={formatMoney(fee + tax)} />
            <KpiCard label="Slippage" value={formatMoney(slippage)} />
          </section>
          <OrderPlanTable rows={rows} />
        </>
      )}
    </div>
  );
}
