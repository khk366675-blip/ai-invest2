import path from "node:path";

export const projectRoot = path.resolve(process.cwd(), "..");

export const dataFiles = {
  summary: "results/korea_rally_2020_2021/summary.json",
  report: "results/korea_rally_2020_2021/report.md",
  equityCurve: "results/korea_rally_2020_2021/equity_curve.csv",
  benchmarkCurve: "results/korea_rally_2020_2021/benchmark_curve.csv",
  monthlyReturns: "results/korea_rally_2020_2021/monthly_returns.csv",
  positions: "results/korea_rally_2020_2021/positions.csv",
  trades: "results/korea_rally_2020_2021/trades.csv",
  currentSignal: "results/korea_rally_2020_2021/current_signal.csv",
  variantSignalA: "results/korea_rally_2020_2021/current_signal_variant_a.csv",
  signalB33: "results/korea_rally_2020_2021/current_signal_b33.csv",
  summaryVariants: "results/korea_rally_2020_2021/summary_variants.csv",
  summaryMaxPosition: "results/korea_rally_2020_2021/summary_max_position.csv",
  rebalanceFrequency: "results/rebalance_frequency_comparison.csv",
  rebalanceMonthly: "results/rebalance_frequency_monthly_returns.csv",
  dailyMonitoring: "results/daily_monitoring_status.csv",
  dailyMonitoringReport: "results/daily_monitoring_report.md",
  orderPlan: "live/order_plan.csv",
  orderPlanReport: "live/order_plan.md",
};

export function resolveProjectPath(relativePath: string) {
  return path.join(projectRoot, relativePath);
}
