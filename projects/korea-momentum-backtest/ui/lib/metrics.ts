import type { CsvRow } from "@/lib/csv";
import { asNumber } from "@/lib/format";

export function mergeEquityBenchmark(equity: CsvRow[], benchmark: CsvRow[]) {
  const bench = new Map(benchmark.map((row) => [String(row.date), asNumber(row.benchmark_value)]));
  return equity.map((row) => ({
    date: String(row.date),
    strategy: asNumber(row.portfolio_value),
    kospi: bench.get(String(row.date)) ?? null,
  }));
}

export function drawdownSeries(equity: CsvRow[]) {
  let peak = 0;
  return equity.map((row) => {
    const value = asNumber(row.portfolio_value);
    peak = Math.max(peak, value);
    const drawdown = peak > 0 ? value / peak - 1 : 0;
    return { date: String(row.date), drawdown };
  });
}

export function latestExposure(equity: CsvRow[], signal: CsvRow[]) {
  const selected = signal.filter((row) => row.selected === true || row.selected === "True");
  const signalExposure = selected.reduce((sum, row) => sum + asNumber(row.target_weight), 0);
  if (signalExposure > 0) {
    return { stock: signalExposure, cash: Math.max(0, 1 - signalExposure) };
  }
  const last = equity[equity.length - 1];
  const cash = last ? asNumber(last.cash_weight) : 0;
  return { stock: Math.max(0, 1 - cash), cash };
}

export function riskStatus(rows: CsvRow[]) {
  if (rows.some((row) => String(row.status).toLowerCase() === "alert")) return "Alert";
  if (rows.some((row) => String(row.status).toLowerCase() === "watch")) return "Watch";
  return rows.length > 0 ? "Normal" : "Unknown";
}

export function latestDate(rows: CsvRow[], key = "date") {
  return rows.length ? String(rows[rows.length - 1][key] ?? "-") : "-";
}
