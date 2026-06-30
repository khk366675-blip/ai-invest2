import { DataTable } from "@/components/DataTable";
import { KpiCard } from "@/components/KpiCard";
import { dataFiles, readCsv, readJson } from "@/lib/data";
import { asNumber, formatMoney, formatPercent } from "@/lib/format";

type Summary = Record<string, number>;

export default function BacktestPage() {
  const summary = readJson<Summary>(dataFiles.summary);
  const variants = readCsv(dataFiles.summaryVariants);
  const maxPosition = readCsv(dataFiles.summaryMaxPosition);
  const trades = readCsv(dataFiles.trades);
  const tradeByTicker = Object.values(
    trades.reduce<Record<string, Record<string, string | number>>>((acc, row) => {
      const tic = String(row.tic);
      if (!acc[tic]) acc[tic] = { tic, buy: 0, sell: 0, trades: 0 };
      const gross = asNumber(row.gross_amount);
      if (String(row.side).toLowerCase() === "buy") acc[tic].buy = asNumber(acc[tic].buy) + gross;
      if (String(row.side).toLowerCase() === "sell") acc[tic].sell = asNumber(acc[tic].sell) + gross;
      acc[tic].trades = asNumber(acc[tic].trades) + 1;
      return acc;
    }, {}),
  );

  const perfColumns = [
    { key: "variant", label: "Variant" },
    { key: "period", label: "Period" },
    { key: "strategy_return", label: "Strategy", format: "percent" as const },
    { key: "kospi_return", label: "KOSPI", format: "percent" as const },
    { key: "excess_return", label: "Excess", format: "percent" as const },
    { key: "max_drawdown", label: "MDD", format: "percent" as const },
    { key: "sharpe", label: "Sharpe" },
    { key: "number_of_trades", label: "Trades" },
    { key: "turnover", label: "Turnover" },
  ];

  return (
    <div className="space-y-6">
      <section className="grid gap-4 md:grid-cols-4">
        <KpiCard label="Variant A Return" value={summary ? formatPercent(summary.strategy_return) : "-"} tone="positive" />
        <KpiCard label="KOSPI Return" value={summary ? formatPercent(summary.kospi_return) : "-"} />
        <KpiCard label="Max Drawdown" value={summary ? formatPercent(summary.max_drawdown) : "-"} tone="negative" />
        <KpiCard label="Trade Cost" value={summary ? formatMoney(summary.total_trade_cost) : "-"} />
      </section>

      <section>
        <h2 className="mb-3 text-base font-semibold text-white">Variant Comparison</h2>
        <DataTable rows={variants} columns={perfColumns} />
      </section>

      <section>
        <h2 className="mb-3 text-base font-semibold text-white">Max Position Sensitivity</h2>
        <DataTable rows={maxPosition} columns={perfColumns} />
      </section>

      <section>
        <h2 className="mb-3 text-base font-semibold text-white">Trades by Ticker</h2>
        <DataTable
          rows={tradeByTicker}
          columns={[
            { key: "tic", label: "Tic" },
            { key: "buy", label: "Buy Gross", format: "money" },
            { key: "sell", label: "Sell Gross", format: "money" },
            { key: "trades", label: "Trades" },
          ]}
        />
      </section>
    </div>
  );
}
